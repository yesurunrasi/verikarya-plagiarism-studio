"""TDD tests for VeriKarya v3.0 Phase 1 Foundation: Migrations 004/005, KMS Crypto, RLS, & Taskiq/DB Jobs."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from verikarya_api.infrastructure.database import (
    apply_rls_webhook_lookup_context,
    create_engine_for_url,
    init_db_schema,
)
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


def test_migrations_v4_and_v5_are_reversible_and_preserve_submissions(
    tmp_path: Path,
) -> None:
    from verikarya_api.infrastructure.storage import SubmissionFileStore
    from verikarya_api.services.seed_service import seed_initial_workspace

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'v3_mig.db').as_posix()}"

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

                # Verify new tables and scoring_version column exist
                tables = {
                    str(r[0])
                    for r in (
                        await conn.execute(
                            text("SELECT name FROM sqlite_master WHERE type='table'")
                        )
                    ).fetchall()
                }
                assert {
                    "scan_jobs",
                    "tenant_provider_configs",
                    "document_zones",
                    "corpus_chunks",
                    "oai_repositories",
                    "hydration_cache",
                }.issubset(tables)

                rep_cols = {
                    str(r[1])
                    for r in (
                        await conn.execute(
                            text("PRAGMA table_info(similarity_reports)")
                        )
                    ).fetchall()
                }
                assert "scoring_version" in rep_cols

                # Rollback V6 -> V5 -> V4 -> V3 cleanly
                rolled_v6 = await rollback_migration(conn, MIGRATION_V5)
                assert rolled_v6 == [MIGRATION_V6]
                rolled_v5 = await rollback_migration(conn, MIGRATION_V4)
                assert rolled_v5 == [MIGRATION_V5]
                rolled_v4 = await rollback_migration(conn, MIGRATION_V3)
                assert rolled_v4 == [MIGRATION_V4]
                assert await get_applied_migrations(conn) == [
                    MIGRATION_V1,
                    MIGRATION_V2,
                    MIGRATION_V3,
                ]

                sub_count = (
                    await conn.execute(text("SELECT COUNT(*) FROM submissions"))
                ).scalar_one()
                assert sub_count == 2

                # Re-apply V4, V5, & V6 cleanly
                reapplied = await apply_migrations(conn)
                assert reapplied == [MIGRATION_V4, MIGRATION_V5, MIGRATION_V6]
        finally:
            await eng.dispose()

    asyncio.run(_run())


def test_aes256_gcm_kms_envelope_encryption_roundtrip_and_tamper_rejection() -> None:
    from verikarya_api.core.crypto import (
        decrypt_provider_credentials,
        encrypt_provider_credentials,
        mask_secret_key,
    )

    secret_payload = {"api_key": "vk_live_secret_1234567890", "email": "admin@kampus.ac.id"}
    ct1, nonce1 = encrypt_provider_credentials(secret_payload, tenant_id="tenant-a")
    ct2, nonce2 = encrypt_provider_credentials(secret_payload, tenant_id="tenant-a")

    # Unique 96-bit nonce per encryption -> ciphertexts must differ
    assert len(nonce1) == 12
    assert nonce1 != nonce2
    assert ct1 != ct2

    decrypted = decrypt_provider_credentials(ct1, nonce1, tenant_id="tenant-a")
    assert decrypted == secret_payload

    # Wrong tenant AAD or tampered ciphertext MUST fail closed
    with pytest.raises(ValueError):
        decrypt_provider_credentials(ct1, nonce1, tenant_id="tenant-b")
    tampered = bytes([ct1[0] ^ 0xFF]) + ct1[1:]
    with pytest.raises(ValueError):
        decrypt_provider_credentials(tampered, nonce1, tenant_id="tenant-a")

    assert mask_secret_key("vk_live_secret_9876") == "****9876"
    assert mask_secret_key("abc") == "****"


def test_rls_webhook_lookup_context_executes_scoped_guc_on_postgres() -> None:
    executed: list[tuple[str, dict[str, object]]] = []

    class _FakeDialect:
        name = "postgresql"

    class _FakeBind:
        dialect = _FakeDialect()

    class _FakeSess:
        def get_bind(self) -> object:
            return _FakeBind()

        async def execute(self, stmt: object, params: dict[str, object]) -> None:
            executed.append((str(stmt), params))

    asyncio.run(
        apply_rls_webhook_lookup_context(
            _FakeSess(),  # type: ignore[arg-type]
            lookup_ref="tca-sub-999",
            tenant_slug="univ-nusantara",
        )
    )
    sql_joined = " ".join(s for s, _ in executed)
    assert "app.webhook_lookup_ref" in sql_joined
    assert "app.webhook_tenant_slug" in sql_joined


def test_redis_jwt_jti_revocation_fallback_and_roundtrip() -> None:
    from verikarya_api.core import security

    class _FakeRedis:
        def __init__(self) -> None:
            self.data: dict[str, tuple[str, int]] = {}

        def setex(self, key: str, ttl: int, value: str) -> bool:
            self.data[key] = (value, ttl)
            return True

        def exists(self, key: str) -> int:
            return 1 if key in self.data else 0

    fake = _FakeRedis()
    security.configure_jwt_revocation_redis(fake)
    try:
        security.revoke_jti("jti-cross-replica-001")
        assert "vk:jwt:revoked:jti-cross-replica-001" in fake.data
        assert security.is_jti_revoked("jti-cross-replica-001") is True
        assert security.is_jti_revoked("jti-unknown-999") is False
    finally:
        security.configure_jwt_revocation_redis(None)


def test_durable_scan_jobs_persist_in_db_and_enforce_idempotency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from verikarya_api.core.config import settings
    from verikarya_api.main import create_app

    monkeypatch.setattr(settings, "enable_live_external_apis", False)
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'jobs.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")

    with TestClient(app) as client:
        tok = client.post("/v1/auth/demo-session?role=instructor").json()["access_token"]
        headers = {
            "Authorization": f"Bearer {tok}",
            "Idempotency-Key": "idemp-test-001",
        }
        payload = {
            "title": "Uji Durable Job Idempoten",
            "filename": "Uji_Durable.txt",
            "faculty": "Fakultas Ilmu Komputer",
            "deposit_policy": "NO_REPOSITORY",
            "text_content": (
                "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
                "mampu mendeteksi salinan leksikal lintas dokumen akademik pada skala "
                "repositori kampus perguruan tinggi modern."
            ),
        }
        r1 = client.post("/v1/submissions/text/async", headers=headers, json=payload)
        assert r1.status_code == 202
        job_id_1 = r1.json()["job_id"]

        # Same Idempotency-Key MUST return the exact same job_id without double-scanning
        r2 = client.post("/v1/submissions/text/async", headers=headers, json=payload)
        assert r2.status_code == 202
        assert r2.json()["job_id"] == job_id_1

        # Stream SSE to completion
        sse = client.get(
            f"/v1/submissions/jobs/{job_id_1}/events",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert sse.status_code == 200
        assert "event: complete" in sse.text

        # Job record MUST exist durably in scan_jobs DB table
        async def _check_db() -> tuple[str, str | None]:
            eng = create_engine_for_url(db_url)
            try:
                async with eng.connect() as conn:
                    row = (
                        await conn.execute(
                            text("SELECT status, report_id FROM scan_jobs WHERE id = :jid"),
                            {"jid": job_id_1},
                        )
                    ).first()
                    assert row is not None
                    return (str(row[0]), str(row[1]) if row[1] else None)
            finally:
                await eng.dispose()

        st, rep_id = asyncio.run(_check_db())
        assert st == "COMPLETED"
        assert rep_id is not None
