"""Durable tenant-isolated async scan job registry with DB persistence & Redis Pub/Sub SSE."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.security import REVIEWER_ROLES, AuthenticatedUser
from ..infrastructure.database import apply_rls_tenant_context
from ..infrastructure.models import ScanJob
from ..workers.taskiq_broker import (
    is_distributed_queue_enabled,
    publish_job_event_redis,
    subscribe_job_events_redis,
)

logger = logging.getLogger(__name__)

MAX_TRACKED_JOBS = 128
MAX_CONCURRENT_SCANS = 4
MAX_ACTIVE_JOBS = 16
SSE_HEARTBEAT_SECONDS = 15.0
JOB_TTL_SECONDS = 1800.0

VALID_ENGINE_MODES = frozenset(
    {
        "verikarya_sovereign_v6",
        "copyleaks_v3",
        "drillbit_v1",
        "turnitin_tca_v1",
    }
)


class JobQueueOverloadedError(RuntimeError):
    """Raised when active background scan jobs exceed bounded worker capacity."""


@dataclass
class ScanJobState:
    """In-flight or completed async similarity scan job with SSE event history."""

    job_id: str
    tenant_id: str
    user_id: str
    status: str = "QUEUED"
    engine_mode: str = "verikarya_sovereign_v6"
    batch_id: str | None = None
    created_at: float = field(default_factory=time.monotonic)
    events: list[tuple[str, dict[str, object]]] = field(default_factory=list)
    done: bool = False
    subscribers: list[asyncio.Queue[tuple[str, dict[str, object]] | None]] = (
        field(default_factory=list)
    )
    task: asyncio.Task[None] | None = None


class ScanJobRegistry:
    """Manages async scan jobs with PostgreSQL/SQLite persistence & Redis Pub/Sub SSE."""

    def __init__(
        self,
        max_jobs: int = MAX_TRACKED_JOBS,
        *,
        max_concurrent: int = MAX_CONCURRENT_SCANS,
        max_active_jobs: int = MAX_ACTIVE_JOBS,
    ) -> None:
        self._max_jobs = max(8, max_jobs)
        self._max_concurrent = max(1, max_concurrent)
        self._max_active_jobs = max(self._max_concurrent, max_active_jobs)
        self._jobs: OrderedDict[str, ScanJobState] = OrderedDict()
        self._semaphore: asyncio.Semaphore | None = None

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(self._max_concurrent)
        return self._semaphore

    def active_job_count(self) -> int:
        return sum(1 for j in self._jobs.values() if not j.done)

    def _evict_stale(self) -> None:
        now = time.monotonic()
        stale = [
            jid
            for jid, j in self._jobs.items()
            if j.done and (now - j.created_at) > JOB_TTL_SECONDS
        ]
        for jid in stale:
            self._jobs.pop(jid, None)
        while len(self._jobs) >= self._max_jobs:
            oldest_done = next(
                (jid for jid, j in self._jobs.items() if j.done), None
            )
            if oldest_done is None:
                break
            self._jobs.pop(oldest_done, None)

    def create_job(
        self,
        user: AuthenticatedUser,
        *,
        job_id: str | None = None,
        engine_mode: str = "verikarya_sovereign_v6",
        batch_id: str | None = None,
    ) -> ScanJobState:
        self._evict_stale()
        job = ScanJobState(
            job_id=job_id or str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            engine_mode=engine_mode,
            batch_id=batch_id,
        )
        self._jobs[job.job_id] = job
        return job

    def get_job_for_user(
        self, job_id: str, user: AuthenticatedUser
    ) -> ScanJobState | None:
        job = self._jobs.get(job_id)
        if job is None or job.tenant_id != user.tenant_id:
            return None
        if user.role not in REVIEWER_ROLES and job.user_id != user.user_id:
            return None
        return job

    async def find_existing_idempotent_job(
        self,
        session: AsyncSession,
        user: AuthenticatedUser,
        idempotency_key: str | None,
    ) -> ScanJob | None:
        cleaned = (idempotency_key or "").strip()[:128]
        if not cleaned:
            return None
        await apply_rls_tenant_context(session, user.tenant_id)
        stmt = select(ScanJob).where(
            ScanJob.tenant_id == user.tenant_id,
            ScanJob.idempotency_key == cleaned,
        )
        row = (await session.execute(stmt)).scalars().first()
        if row is None:
            return None
        if user.role not in REVIEWER_ROLES and row.user_id != user.user_id:
            return None
        return row

    async def get_db_job_for_user(
        self,
        session: AsyncSession,
        job_id: str,
        user: AuthenticatedUser,
    ) -> ScanJob | None:
        await apply_rls_tenant_context(session, user.tenant_id)
        stmt = select(ScanJob).where(
            ScanJob.id == job_id,
            ScanJob.tenant_id == user.tenant_id,
        )
        row = (await session.execute(stmt)).scalars().first()
        if row is None:
            return None
        if user.role not in REVIEWER_ROLES and row.user_id != user.user_id:
            return None
        return row

    async def persist_new_db_job(
        self,
        session: AsyncSession,
        user: AuthenticatedUser,
        *,
        job_id: str,
        idempotency_key: str | None = None,
        batch_id: str | None = None,
        engine_mode: str = "verikarya_sovereign_v6",
        initial_filters: dict[str, object] | None = None,
    ) -> tuple[ScanJob, bool]:
        """Insert durable ScanJob row; returns (row, created_new) safely handling races."""
        await apply_rls_tenant_context(session, user.tenant_id)
        cleaned_key = (idempotency_key or "").strip()[:128] or None
        now = datetime.now(UTC)
        row = ScanJob(
            id=job_id,
            batch_id=(batch_id or "").strip()[:36] or None,
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            idempotency_key=cleaned_key,
            engine_mode=(
                engine_mode
                if engine_mode in VALID_ENGINE_MODES
                else "verikarya_sovereign_v6"
            ),
            status="QUEUED",
            stage_idx=0,
            progress_pct=0,
            initial_filters_json=json.dumps(initial_filters or {}, ensure_ascii=False),
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        try:
            await session.commit()
            return (row, True)
        except IntegrityError:
            await session.rollback()
            if cleaned_key:
                existing = await self.find_existing_idempotent_job(
                    session, user, cleaned_key
                )
                if existing is not None:
                    return (existing, False)
            raise

    async def update_db_job_state(
        self,
        session_maker: async_sessionmaker[AsyncSession],
        job_id: str,
        tenant_id: str,
        *,
        status: str | None = None,
        stage_idx: int | None = None,
        progress_pct: int | None = None,
        submission_id: str | None = None,
        report_id: str | None = None,
        external_scan_id: str | None = None,
        error_code: str | None = None,
        error_detail: str | None = None,
        completed: bool = False,
    ) -> None:
        """Persist scan_jobs transition atomically in a short DB transaction."""
        try:
            async with session_maker() as sess:
                await apply_rls_tenant_context(sess, tenant_id)
                row = (
                    await sess.execute(
                        select(ScanJob).where(
                            ScanJob.id == job_id,
                            ScanJob.tenant_id == tenant_id,
                        )
                    )
                ).scalars().first()
                if row is None:
                    return
                if status is not None:
                    row.status = status
                if stage_idx is not None:
                    row.stage_idx = stage_idx
                if progress_pct is not None:
                    row.progress_pct = max(0, min(100, progress_pct))
                if submission_id is not None:
                    row.submission_id = submission_id
                if report_id is not None:
                    row.report_id = report_id
                if external_scan_id is not None:
                    row.external_scan_id = external_scan_id
                if error_code is not None:
                    row.error_code = error_code
                if error_detail is not None:
                    row.error_detail = error_detail
                now = datetime.now(UTC)
                row.updated_at = now
                if completed:
                    row.completed_at = now
                await sess.commit()
        except Exception as exc:
            logger.debug("Skipping scan_jobs DB sync for %s: %s", job_id, exc)

    def _publish(
        self, job: ScanJobState, event_name: str, payload: dict[str, object]
    ) -> None:
        item = (event_name, payload)
        job.events.append(item)
        for q in list(job.subscribers):
            q.put_nowait(item)
        if is_distributed_queue_enabled():
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(
                    publish_job_event_redis(job.job_id, event_name, payload)
                )
            except RuntimeError:
                pass

    def emit_stage(
        self,
        job: ScanJobState,
        *,
        stage_idx: int,
        stage: str,
        label: str,
        progress_pct: int,
    ) -> None:
        job.status = "RUNNING"
        self._publish(
            job,
            "stage",
            {
                "stage_idx": stage_idx,
                "stage": stage,
                "label": label,
                "progress_pct": progress_pct,
                "done": progress_pct >= 100,
            },
        )

    def mark_complete(
        self,
        job: ScanJobState,
        *,
        submission_id: str,
        report_id: str,
        similarity_index_pct: int,
        word_count: int,
    ) -> None:
        job.status = "COMPLETED"
        self._publish(
            job,
            "complete",
            {
                "job_id": job.job_id,
                "submission_id": submission_id,
                "report_id": report_id,
                "status": "COMPLETED",
                "similarity_index_pct": similarity_index_pct,
                "word_count": word_count,
            },
        )
        job.done = True
        for q in list(job.subscribers):
            q.put_nowait(None)

    def mark_failed(self, job: ScanJobState, message: str) -> None:
        job.status = "FAILED"
        self._publish(
            job,
            "error",
            {"job_id": job.job_id, "status": "FAILED", "detail": message},
        )
        job.done = True
        for q in list(job.subscribers):
            q.put_nowait(None)

    def start_background_job(
        self,
        user: AuthenticatedUser,
        runner: Callable[[ScanJobState], Coroutine[object, object, None]],
        *,
        job_id: str | None = None,
        engine_mode: str = "verikarya_sovereign_v6",
        batch_id: str | None = None,
    ) -> ScanJobState:
        self._evict_stale()
        if self.active_job_count() >= self._max_active_jobs:
            raise JobQueueOverloadedError(
                "Antrean pemindaian sedang penuh. Silakan coba beberapa saat lagi."
            )
        job = self.create_job(
            user,
            job_id=job_id,
            engine_mode=engine_mode,
            batch_id=batch_id,
        )
        sem = self._get_semaphore()

        async def _guarded_runner() -> None:
            async with sem:
                await runner(job)

        job.task = asyncio.create_task(_guarded_runner())
        return job

    async def stream_events(self, job: ScanJobState) -> AsyncIterator[str]:
        """Yield prior events immediately, then push live updates with keepalive."""
        q: asyncio.Queue[tuple[str, dict[str, object]] | None] = asyncio.Queue()
        prior = list(job.events)
        was_done_at_start = job.done
        if not was_done_at_start:
            job.subscribers.append(q)

        try:
            for ev_name, payload in prior:
                yield f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if was_done_at_start:
                return

            while True:
                try:
                    item = await asyncio.wait_for(
                        q.get(), timeout=SSE_HEARTBEAT_SECONDS
                    )
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if item is None:
                    break
                ev_name, payload = item
                yield f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            if q in job.subscribers:
                job.subscribers.remove(q)

    async def stream_db_or_pubsub_events(
        self, db_job: ScanJob
    ) -> AsyncIterator[str]:
        """Fallback SSE stream for jobs owned by another replica or post-restart DB rows."""
        if db_job.status == "COMPLETED" and db_job.report_id:
            payload = {
                "job_id": db_job.id,
                "submission_id": db_job.submission_id,
                "report_id": db_job.report_id,
                "status": "COMPLETED",
            }
            yield f"event: complete\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            return
        if db_job.status.startswith("FAILED"):
            payload = {
                "job_id": db_job.id,
                "status": db_job.status,
                "detail": db_job.error_detail
                or "Pemindaian naskah gagal diproses oleh server.",
            }
            yield f"event: error\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            return

        if is_distributed_queue_enabled():
            async for item in subscribe_job_events_redis(
                db_job.id, heartbeat_seconds=SSE_HEARTBEAT_SECONDS
            ):
                if item is None:
                    yield ": keepalive\n\n"
                    continue
                ev_name, ev_data = item
                yield f"event: {ev_name}\ndata: {json.dumps(ev_data, ensure_ascii=False)}\n\n"
            return

        stage_payload = {
            "stage_idx": db_job.stage_idx,
            "stage": db_job.status,
            "label": "Menunggu pembaruan status pemindaian...",
            "progress_pct": db_job.progress_pct,
            "done": False,
        }
        yield f"event: stage\ndata: {json.dumps(stage_payload, ensure_ascii=False)}\n\n"

    async def shutdown(self) -> None:
        tasks = [
            j.task
            for j in self._jobs.values()
            if j.task is not None and not j.task.done()
        ]
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
