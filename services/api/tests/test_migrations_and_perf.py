"""Tests for reversible DB migrations (up -> down -> up) & performance caches."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import attributes

from verikarya_api.core.security import AuthenticatedUser
from verikarya_api.infrastructure.database import create_engine_for_url, init_db_schema
from verikarya_api.infrastructure.migrations import (
    MIGRATION_V1,
    MIGRATION_V2,
    MIGRATION_V3,
    MIGRATION_V4,
    MIGRATION_V5,
    MIGRATION_V6,
    apply_migrations,
    get_applied_migrations,
    rollback_migration,
)
from verikarya_api.infrastructure.storage import SubmissionFileStore
from verikarya_api.repositories.submission_repo import list_submissions_for_user
from verikarya_api.services.seed_service import (
    DEMO_INSTRUCTOR_ID,
    DEMO_TENANT_ID,
    seed_initial_workspace,
)


def test_reversible_migrations_up_down_up_preserves_existing_data(tmp_path: Path) -> None:
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'mig.db').as_posix()}"

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            maker = async_sessionmaker(
                bind=eng, expire_on_commit=False, class_=AsyncSession
            )
            store = SubmissionFileStore(tmp_path / "store")
            async with maker() as sess:
                await seed_initial_workspace(sess, store)

            async with eng.begin() as conn:
                applied = await get_applied_migrations(conn)
                assert applied == [
                    MIGRATION_V1,
                    MIGRATION_V2,
                    MIGRATION_V3,
                    MIGRATION_V4,
                    MIGRATION_V5,
                    MIGRATION_V6,
                ]

                # Rollback V6 -> V5 -> V4 -> V3 -> V2 safely (drops indexes before tables/columns)
                rolled_v6 = await rollback_migration(conn, MIGRATION_V5)
                assert rolled_v6 == [MIGRATION_V6]
                rolled_v5 = await rollback_migration(conn, MIGRATION_V4)
                assert rolled_v5 == [MIGRATION_V5]
                rolled_v4 = await rollback_migration(conn, MIGRATION_V3)
                assert rolled_v4 == [MIGRATION_V4]
                rolled_v3 = await rollback_migration(conn, MIGRATION_V2)
                assert rolled_v3 == [MIGRATION_V3]
                assert await get_applied_migrations(conn) == [
                    MIGRATION_V1,
                    MIGRATION_V2,
                ]
                rep_cols_down = {
                    str(r[1])
                    for r in (
                        await conn.execute(
                            text("PRAGMA table_info(similarity_reports)")
                        )
                    ).fetchall()
                }
                assert "ai_display_label" not in rep_cols_down
                assert "tca_submission_id" not in rep_cols_down
                assert "scoring_version" not in rep_cols_down

                # Rollback V2 -> V1 safely (drops composite indexes before column)
                rolled = await rollback_migration(conn, MIGRATION_V1)
                assert rolled == [MIGRATION_V2]
                assert await get_applied_migrations(conn) == [MIGRATION_V1]

                cols_after_down = {
                    str(r[1])
                    for r in (
                        await conn.execute(text("PRAGMA table_info(submissions)"))
                    ).fetchall()
                }
                assert "citation_consistency_json" not in cols_after_down

                # Existing user submissions MUST remain intact after rollback
                sub_count = (
                    await conn.execute(text("SELECT COUNT(*) FROM submissions"))
                ).scalar_one()
                assert sub_count == 2

                # Re-apply V2..V6 cleanly
                reapplied = await apply_migrations(conn)
                assert reapplied == [
                    MIGRATION_V2,
                    MIGRATION_V3,
                    MIGRATION_V4,
                    MIGRATION_V5,
                    MIGRATION_V6,
                ]
                assert await get_applied_migrations(conn) == [
                    MIGRATION_V1,
                    MIGRATION_V2,
                    MIGRATION_V3,
                    MIGRATION_V4,
                    MIGRATION_V5,
                    MIGRATION_V6,
                ]

                cols_after_up = {
                    str(r[1])
                    for r in (
                        await conn.execute(text("PRAGMA table_info(submissions)"))
                    ).fetchall()
                }
                assert "citation_consistency_json" in cols_after_up

                rep_cols_up = {
                    str(r[1])
                    for r in (
                        await conn.execute(
                            text("PRAGMA table_info(similarity_reports)")
                        )
                    ).fetchall()
                }
                assert "ai_display_label" in rep_cols_up
                assert "tca_submission_id" in rep_cols_up

                idx_names = {
                    str(r[1])
                    for r in (
                        await conn.execute(
                            text("PRAGMA index_list(matched_spans)")
                        )
                    ).fetchall()
                }
                assert "idx_matched_spans_report_tokens" in idx_names
        finally:
            await eng.dispose()

    asyncio.run(_run())


def test_list_submissions_defers_heavy_text_and_scan_caches_citation_consistency(
    tmp_path: Path,
) -> None:
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'perf.db').as_posix()}"

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            maker = async_sessionmaker(
                bind=eng, expire_on_commit=False, class_=AsyncSession
            )
            store = SubmissionFileStore(tmp_path / "store")
            async with maker() as sess:
                await seed_initial_workspace(sess, store)

            user = AuthenticatedUser(
                user_id=DEMO_INSTRUCTOR_ID,
                tenant_id=DEMO_TENANT_ID,
                email="dosen@univ-nusantara.ac.id",
                full_name="Dr. Hendra Wijaya, M.Kom.",
                role="instructor",
            )
            async with maker() as sess:
                rows = await list_submissions_for_user(sess, user)
                assert len(rows) == 2
                # Heavy full-text columns must remain deferred (not loaded into RAM)
                for row in rows:
                    state = attributes.instance_state(row)
                    assert "extracted_text" in state.unloaded
                    assert "sections_json" in state.unloaded
                    # Citation consistency JSON was pre-computed & persisted during scan
                    parsed = json.loads(row.citation_consistency_json)
                    assert "bibliography_entries_found" in parsed
                    assert parsed["bibliography_entries_found"] >= 2
        finally:
            await eng.dispose()

    asyncio.run(_run())


def test_redis_sliding_window_rate_limiter_and_fail_safe_fallback() -> None:
    from verikarya_api.core.rate_limit import RedisSlidingWindowRateLimiter

    class _FakeRedisPipe:
        def __init__(self, store: dict[str, list[tuple[str, float]]]) -> None:
            self._store = store
            self._ops: list[tuple[str, tuple[object, ...]]] = []

        def zremrangebyscore(self, key: str, _min: float, max_score: float) -> _FakeRedisPipe:
            self._ops.append(("zrem", (key, max_score)))
            return self

        def zcard(self, key: str) -> _FakeRedisPipe:
            self._ops.append(("zcard", (key,)))
            return self

        def zrange(self, key: str, start: int, end: int, withscores: bool = False) -> _FakeRedisPipe:
            self._ops.append(("zrange", (key, start, end, withscores)))
            return self

        def zadd(self, key: str, mapping: dict[str, float]) -> _FakeRedisPipe:
            self._ops.append(("zadd", (key, mapping)))
            return self

        def expire(self, key: str, ttl: int) -> _FakeRedisPipe:
            self._ops.append(("expire", (key, ttl)))
            return self

        def execute(self) -> list[object]:
            out: list[object] = []
            for op, args in self._ops:
                if op == "zrem":
                    key, max_score = str(args[0]), float(args[1])  # type: ignore[arg-type]
                    self._store[key] = [
                        (m, s) for m, s in self._store.get(key, []) if s > max_score
                    ]
                    out.append(0)
                elif op == "zcard":
                    out.append(len(self._store.get(str(args[0]), [])))
                elif op == "zrange":
                    rows = sorted(
                        self._store.get(str(args[0]), []), key=lambda x: x[1]
                    )
                    out.append(rows[:1])
                elif op == "zadd":
                    key = str(args[0])
                    mapping = args[1]
                    assert isinstance(mapping, dict)
                    bucket = self._store.setdefault(key, [])
                    for m, s in mapping.items():
                        bucket.append((str(m), float(s)))
                    out.append(1)
                elif op == "expire":
                    out.append(True)
            self._ops.clear()
            return out

    class _FakeRedis:
        def __init__(self, fail: bool = False) -> None:
            self.fail = fail
            self.store: dict[str, list[tuple[str, float]]] = {}

        def pipeline(self) -> _FakeRedisPipe:
            if self.fail:
                raise ConnectionError("redis unreachable")
            return _FakeRedisPipe(self.store)

        def delete(self, *keys: str) -> int:
            for k in keys:
                self.store.pop(k, None)
            return len(keys)

    fake = _FakeRedis()
    limiter = RedisSlidingWindowRateLimiter(
        fake, max_requests=2, window_seconds=10, prefix="test:rl"
    )
    assert limiter.check("10.0.0.1", now_s=100.0) == (True, 0)
    assert limiter.check("10.0.0.1", now_s=101.0) == (True, 0)
    ok, retry = limiter.check("10.0.0.1", now_s=102.0)
    assert ok is False
    assert retry >= 1
    # After sliding window passes, allowed again
    assert limiter.check("10.0.0.1", now_s=112.0) == (True, 0)

    # Redis outage degrades gracefully to bounded in-memory fallback
    fake.fail = True
    assert limiter.check("10.0.0.2", now_s=200.0) == (True, 0)
    assert limiter.check("10.0.0.2", now_s=201.0) == (True, 0)
    ok_fb, retry_fb = limiter.check("10.0.0.2", now_s=202.0)
    assert ok_fb is False
    assert retry_fb >= 1

    # Atomic Lua eval path is preferred whenever Redis client exposes eval()
    class _FakeLuaRedis:
        def __init__(self) -> None:
            self.calls = 0

        def eval(self, script: str, numkeys: int, *args: str) -> list[int]:
            assert "ZREMRANGEBYSCORE" in script
            assert numkeys == 1
            self.calls += 1
            return [1, 0] if self.calls <= 2 else [0, 7]

    lua_redis = _FakeLuaRedis()
    lua_limiter = RedisSlidingWindowRateLimiter(
        lua_redis, max_requests=2, window_seconds=10, prefix="test:lua"
    )
    assert lua_limiter.check("198.51.100.9", now_s=300.0) == (True, 0)
    assert lua_limiter.check("198.51.100.9", now_s=301.0) == (True, 0)
    assert lua_limiter.check("198.51.100.9", now_s=302.0) == (False, 7)
    assert lua_redis.calls == 3


def test_async_submission_live_sse_stream_and_idor_guard(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    from fastapi.testclient import TestClient

    from verikarya_api.core.config import settings
    from verikarya_api.main import create_app

    assert hasattr(monkeypatch, "setattr")
    monkeypatch.setattr(settings, "enable_live_external_apis", False)

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'sse.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")

    with TestClient(app) as client:
        tok_inst = client.post("/v1/auth/demo-session?role=instructor").json()[
            "access_token"
        ]
        tok_stu = client.post("/v1/auth/demo-session?role=student").json()[
            "access_token"
        ]

        resp = client.post(
            "/v1/submissions/text/async",
            headers={"Authorization": f"Bearer {tok_inst}"},
            json={
                "title": "Uji Streaming SSE Asinkron",
                "filename": "Uji_SSE.txt",
                "faculty": "Fakultas Ilmu Komputer",
                "deposit_policy": "NO_REPOSITORY",
                "text_content": (
                    "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
                    "mampu mendeteksi salinan leksikal lintas dokumen akademik pada skala "
                    "repositori kampus perguruan tinggi modern."
                ),
            },
        )
        assert resp.status_code == 202
        body = resp.json()
        job_id = body["job_id"]
        assert body["events_url"] == f"/v1/submissions/jobs/{job_id}/events"

        # Another student cannot hijack instructor's scan job stream (IDOR blocked -> 404)
        idor_resp = client.get(
            f"/v1/submissions/jobs/{job_id}/events",
            headers={"Authorization": f"Bearer {tok_stu}"},
        )
        assert idor_resp.status_code == 404

        # Owner receives live 4-stage progress + terminal complete event with report_id
        sse_resp = client.get(
            f"/v1/submissions/jobs/{job_id}/events",
            headers={"Authorization": f"Bearer {tok_inst}"},
        )
        assert sse_resp.status_code == 200
        assert "text/event-stream" in sse_resp.headers["content-type"]
        stream_text = sse_resp.text
        assert "event: stage" in stream_text
        assert "STAGE_0_FORENSICS" in stream_text
        assert "STAGE_3_SCORING" in stream_text
        assert "event: complete" in stream_text
        assert '"report_id"' in stream_text
