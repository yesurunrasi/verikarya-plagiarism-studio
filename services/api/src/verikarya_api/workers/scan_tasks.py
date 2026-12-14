"""Taskiq worker tasks executing similarity scans & rescans out-of-process."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select

from ..core.config import settings
from ..core.security import AuthenticatedUser
from ..infrastructure.database import AsyncSessionLocal, apply_rls_tenant_context
from ..infrastructure.models import ScanJob, SimilarityReport
from ..infrastructure.storage import SubmissionFileStore
from ..services.scan_service import rescan_existing_submission
from .taskiq_broker import broker, publish_job_event_redis

logger = logging.getLogger(__name__)


@broker.task(task_name="verikarya.scan.rescan_report")
async def task_rescan_report(
    job_id: str,
    report_id: str,
    tenant_id: str,
    user_id: str,
    user_email: str,
    user_name: str,
    user_role: str,
) -> dict[str, object]:
    """Execute report rescan asynchronously inside a Taskiq worker process."""
    user = AuthenticatedUser(
        user_id=user_id,
        tenant_id=tenant_id,
        email=user_email,
        full_name=user_name,
        role=user_role,
    )
    async with AsyncSessionLocal() as session:
        await apply_rls_tenant_context(session, tenant_id)
        job_row = (
            await session.execute(
                select(ScanJob).where(
                    ScanJob.id == job_id, ScanJob.tenant_id == tenant_id
                )
            )
        ).scalars().first()
        rep_row = (
            await session.execute(
                select(SimilarityReport).where(
                    SimilarityReport.id == report_id,
                    SimilarityReport.tenant_id == tenant_id,
                )
            )
        ).scalars().first()
        if rep_row is None:
            if job_row is not None:
                job_row.status = "FAILED"
                job_row.error_code = "REPORT_NOT_FOUND"
                job_row.error_detail = "Laporan tidak ditemukan."
                job_row.updated_at = datetime.now(UTC)
                await session.commit()
            await publish_job_event_redis(
                job_id,
                "error",
                {"job_id": job_id, "status": "FAILED", "detail": "Laporan tidak ditemukan."},
            )
            return {"job_id": job_id, "status": "FAILED"}

        try:
            if job_row is not None:
                job_row.status = "RUNNING"
                job_row.stage_idx = 1
                job_row.progress_pct = 35
                job_row.attempt_count += 1
                job_row.updated_at = datetime.now(UTC)
                await session.commit()
            await publish_job_event_redis(
                job_id,
                "stage",
                {
                    "stage_idx": 1,
                    "stage": "STAGE_1_RETRIEVAL",
                    "label": "Pemindaian ulang korpus & deteksi AI",
                    "progress_pct": 45,
                    "done": False,
                },
            )
            updated = await rescan_existing_submission(session, rep_row, user)
            if job_row is not None:
                job_row.status = "COMPLETED"
                job_row.stage_idx = 3
                job_row.progress_pct = 100
                job_row.report_id = updated.id
                job_row.submission_id = updated.submission_id
                job_row.completed_at = datetime.now(UTC)
                job_row.updated_at = datetime.now(UTC)
                await session.commit()
            complete_payload: dict[str, object] = {
                "job_id": job_id,
                "submission_id": updated.submission_id,
                "report_id": updated.id,
                "status": "COMPLETED",
                "similarity_index_pct": updated.similarity_index_pct,
                "word_count": updated.submission.word_count,
            }
            await publish_job_event_redis(job_id, "complete", complete_payload)
            return complete_payload
        except Exception as exc:
            logger.exception("Taskiq rescan job %s failed: %s", job_id, exc)
            await session.rollback()
            if job_row is not None:
                job_row.status = "FAILED"
                job_row.error_code = "RESCAN_FAILED"
                job_row.error_detail = "Pemindaian ulang gagal diproses oleh worker."
                job_row.updated_at = datetime.now(UTC)
                await session.commit()
            await publish_job_event_redis(
                job_id,
                "error",
                {
                    "job_id": job_id,
                    "status": "FAILED",
                    "detail": "Pemindaian ulang gagal diproses oleh worker.",
                },
            )
            return {"job_id": job_id, "status": "FAILED"}


def get_worker_file_store() -> SubmissionFileStore:
    return SubmissionFileStore(settings.storage_dir)
