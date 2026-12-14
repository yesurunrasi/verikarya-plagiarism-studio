"""TDD tests for Migration 006, Better Auth bridge security, zero cross-user breach, and public-repo hygiene."""

from __future__ import annotations

import asyncio
import re
import secrets
import time
import uuid
from pathlib import Path

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_bridge_jwt(
    *,
    secret: str,
    sub: str,
    email: str,
    name: str,
    jti: str | None = None,
    ttl_seconds: int = 120,
    iss: str = "verikarya-better-auth",
    aud: str = "verikarya-api",
    email_verified: bool = True,
) -> str:
    now = int(time.time())
    payload = {
        "sub": sub,
        "email": email,
        "name": name,
        "email_verified": email_verified,
        "iss": iss,
        "aud": aud,
        "jti": jti or uuid.uuid4().hex,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def test_migration_006_reversible_up_down_up(tmp_path: Path) -> None:
    from verikarya_api.infrastructure.database import (
        create_engine_for_url,
        init_db_schema,
    )
    from verikarya_api.infrastructure.migrations import (
        MIGRATION_V5,
        MIGRATION_V6,
        apply_migrations,
        get_applied_migrations,
        rollback_migration,
    )

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'mig6.db').as_posix()}"

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            async with eng.begin() as conn:
                applied = await get_applied_migrations(conn)
                assert MIGRATION_V6 in applied
                user_cols = {
                    str(r[1])
                    for r in (
                        await conn.execute(text("PRAGMA table_info(users)"))
                    ).fetchall()
                }
                assert {"auth_provider", "external_auth_id"}.issubset(user_cols)

                tpc_cols = {
                    str(r[1])
                    for r in (
                        await conn.execute(
                            text("PRAGMA table_info(tenant_provider_configs)")
                        )
                    ).fetchall()
                }
                assert "owner_user_id" in tpc_cols

                rolled = await rollback_migration(conn, MIGRATION_V5)
                assert rolled == [MIGRATION_V6]
                assert MIGRATION_V6 not in await get_applied_migrations(conn)

                user_cols_down = {
                    str(r[1])
                    for r in (
                        await conn.execute(text("PRAGMA table_info(users)"))
                    ).fetchall()
                }
                assert "external_auth_id" not in user_cols_down

                reapplied = await apply_migrations(conn)
                assert reapplied == [MIGRATION_V6]
                assert MIGRATION_V6 in await get_applied_migrations(conn)
        finally:
            await eng.dispose()

    asyncio.run(_run())


def test_better_auth_bridge_anti_replay_and_account_takeover_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.core.config import settings
    from verikarya_api.main import create_app

    bridge_key = secrets.token_urlsafe(36)
    monkeypatch.setattr(settings, "auth_bridge_secret", bridge_key)
    monkeypatch.setattr(settings, "enable_live_external_apis", False)

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'ba_bridge.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")

    with TestClient(app) as client:
        # 1. Missing or invalid bridge header -> 401
        assert client.post("/v1/auth/better-auth/exchange").status_code == 401
        bad_sig = _make_bridge_jwt(
            secret=secrets.token_urlsafe(36),
            sub="ba_bad",
            email="bad@example.com",
            name="Bad Sig",
        )
        assert (
            client.post(
                "/v1/auth/better-auth/exchange",
                headers={"X-Better-Auth-Bridge": bad_sig},
            ).status_code
            == 401
        )

        # 2. Excessively long TTL (>300s) -> rejected 401
        long_ttl = _make_bridge_jwt(
            secret=bridge_key,
            sub="ba_long",
            email="long@example.com",
            name="Long TTL",
            ttl_seconds=900,
        )
        assert (
            client.post(
                "/v1/auth/better-auth/exchange",
                headers={"X-Better-Auth-Bridge": long_ttl},
            ).status_code
            == 401
        )

        # 3. Valid single-use bridge token -> provisions personal isolated workspace (role='owner')
        tok_bridge = _make_bridge_jwt(
            secret=bridge_key,
            sub="ba_user_alice_01",
            email="alice@research.id",
            name="Dr. Alice Pratama",
        )
        ok_r = client.post(
            "/v1/auth/better-auth/exchange",
            headers={"X-Better-Auth-Bridge": tok_bridge},
        )
        assert ok_r.status_code == 200
        data = ok_r.json()
        assert data["user"]["email"] == "alice@research.id"
        assert data["user"]["role"] == "owner"
        assert data["user"]["tenant_id"]

        # 4. Replaying the EXACT same bridge JWT -> strictly rejected (401)
        replay_r = client.post(
            "/v1/auth/better-auth/exchange",
            headers={"X-Better-Auth-Bridge": tok_bridge},
        )
        assert replay_r.status_code == 401

        # 5. Re-exchange with a fresh jti returns the SAME user & personal tenant idempotently
        tok_bridge_2 = _make_bridge_jwt(
            secret=bridge_key,
            sub="ba_user_alice_01",
            email="alice@research.id",
            name="Dr. Alice Pratama",
        )
        ok_r2 = client.post(
            "/v1/auth/better-auth/exchange",
            headers={"X-Better-Auth-Bridge": tok_bridge_2},
        )
        assert ok_r2.status_code == 200
        assert ok_r2.json()["user"]["user_id"] == data["user"]["user_id"]
        assert ok_r2.json()["user"]["tenant_id"] == data["user"]["tenant_id"]

        # 6. Anti-Account-Takeover: Better Auth account using an existing local instructor email -> 409!
        hijack_tok = _make_bridge_jwt(
            secret=bridge_key,
            sub="ba_attacker_99",
            email="dosen@univ-nusantara.ac.id",
            name="Attacker",
        )
        hijack_r = client.post(
            "/v1/auth/better-auth/exchange",
            headers={"X-Better-Auth-Bridge": hijack_tok},
        )
        assert hijack_r.status_code == 409


def test_cross_user_zero_breach_for_submissions_reports_and_custom_api_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.core.config import settings
    from verikarya_api.main import create_app
    from verikarya_api.services.provider_config_service import (
        resolve_tenant_provider_keys,
    )

    bridge_key = secrets.token_urlsafe(36)
    monkeypatch.setattr(settings, "auth_bridge_secret", bridge_key)
    monkeypatch.setattr(settings, "enable_live_external_apis", False)
    monkeypatch.setattr(settings, "serper_api_key", "")
    monkeypatch.setattr(settings, "openalex_api_key", "")
    monkeypatch.setattr(settings, "gptzero_api_key", "")

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'zero_breach.db').as_posix()}"
    app = create_app(
        database_url=db_url,
        storage_dir=tmp_path / "uploads",
        seed_demo=False,
    )

    with TestClient(app) as client:
        # Provision User A (Alice) and User B (Budi) via Better Auth bridge
        res_a = client.post(
            "/v1/auth/better-auth/exchange",
            headers={
                "X-Better-Auth-Bridge": _make_bridge_jwt(
                    secret=bridge_key,
                    sub="ba_alice_priv",
                    email="alice.priv@kampus.ac.id",
                    name="Alice Rahma",
                )
            },
        )
        assert res_a.status_code == 200
        tok_a = res_a.json()["access_token"]
        tid_a = res_a.json()["user"]["tenant_id"]
        h_a = {"Authorization": f"Bearer {tok_a}"}

        res_b = client.post(
            "/v1/auth/better-auth/exchange",
            headers={
                "X-Better-Auth-Bridge": _make_bridge_jwt(
                    secret=bridge_key,
                    sub="ba_budi_priv",
                    email="budi.priv@kampus.ac.id",
                    name="Budi Santoso",
                )
            },
        )
        assert res_b.status_code == 200
        tok_b = res_b.json()["access_token"]
        tid_b = res_b.json()["user"]["tenant_id"]
        h_b = {"Authorization": f"Bearer {tok_b}"}

        # Separate isolated personal tenants!
        assert tid_a != tid_b

        # User A saves custom BYOK API keys (Serper, OpenAlex, GPTZero)
        assert (
            client.post(
                "/v1/admin/providers/serper",
                headers=h_a,
                json={"enabled": True, "api_key": "alice_secret_serper_9988"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/v1/admin/providers/openalex",
                headers=h_a,
                json={"enabled": True, "api_key": "alice_secret_oa_7766"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/v1/admin/providers/gptzero",
                headers=h_a,
                json={"enabled": True, "api_key": "alice_secret_gz_5544"},
            ).status_code
            == 200
        )

        # User A uploads a confidential thesis manuscript
        sub_r = client.post(
            "/v1/submissions/text",
            headers=h_a,
            json={
                "title": "Skripsi Rahasia Alice Tentang Kriptografi",
                "filename": "Skripsi_Alice.txt",
                "faculty": "Teknik Informatika",
                "deposit_policy": "NO_REPOSITORY",
                "text_content": (
                    "Penelitian kriptografi pasca-kuantum berbasis kisi (lattice) "
                    "memberikan ketahanan matematis terhadap serangan algoritma Shor "
                    "pada infrastruktur autentikasi akademik nasional tahun 2026."
                ),
            },
        )
        assert sub_r.status_code == 201
        alice_report_id = sub_r.json()["report_id"]

        # ZERO DATA BREACH CHECKS FOR USER B:
        # 1. User B sees 0 submissions
        assert client.get("/v1/submissions", headers=h_b).json() == []

        # 2. User B gets 404 on User A's report and PDF export
        assert (
            client.get(f"/v1/reports/{alice_report_id}", headers=h_b).status_code
            == 404
        )
        assert (
            client.get(
                f"/v1/exports/{alice_report_id}/pdf", headers=h_b
            ).status_code
            == 404
        )

        # 3. User B sees NONE of User A's API keys in catalog or provider list
        assert client.get("/v1/admin/providers", headers=h_b).json() == []
        cat_b = client.get("/v1/admin/providers/catalog", headers=h_b)
        assert cat_b.status_code == 200
        assert "9988" not in cat_b.text
        assert "7766" not in cat_b.text
        assert "5544" not in cat_b.text
        by_b = {item["provider_code"]: item for item in cat_b.json()}
        assert by_b["serper"]["source"] == "unconfigured"
        assert by_b["openalex"]["source"] == "unconfigured"
        assert by_b["gptzero"]["source"] == "unconfigured"

        # 4. Runtime resolver for User B returns empty strings (NEVER User A's paid keys)
        async def _check_keys() -> None:
            async with app.state.session_maker() as sess:
                keys_a = await resolve_tenant_provider_keys(sess, tid_a)
                keys_b = await resolve_tenant_provider_keys(sess, tid_b)
                assert keys_a.serper_api_key == "alice_secret_serper_9988"
                assert keys_a.openalex_api_key == "alice_secret_oa_7766"
                assert keys_a.gptzero_api_key == "alice_secret_gz_5544"
                assert keys_b.serper_api_key == ""
                assert keys_b.openalex_api_key == ""
                assert keys_b.gptzero_api_key == ""

        asyncio.run(_check_keys())

        # 5. User A unlock status reflects unlocked scholarly + web + ai tiers; User B locked
        ul_a = client.get("/v1/admin/providers/unlock-status", headers=h_a)
        ul_b = client.get("/v1/admin/providers/unlock-status", headers=h_b)
        assert ul_a.status_code == 200
        assert ul_b.status_code == 200
        tiers_a = {t["tier_id"]: t["unlocked"] for t in ul_a.json()["tiers"]}
        tiers_b = {t["tier_id"]: t["unlocked"] for t in ul_b.json()["tiers"]}
        assert tiers_a["core_free"] is True
        assert tiers_a["scholarly_unlimited"] is True
        assert tiers_a["web_search"] is True
        assert tiers_a["ai_neural"] is True
        assert tiers_b["core_free"] is True
        assert tiers_b["scholarly_unlimited"] is False
        assert tiers_b["web_search"] is False
        assert tiers_b["ai_neural"] is False


def test_provider_connection_tester_endpoint_never_leaks_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.core.config import settings
    from verikarya_api.main import create_app
    from verikarya_api.services import provider_config_service

    bridge_key = secrets.token_urlsafe(36)
    monkeypatch.setattr(settings, "auth_bridge_secret", bridge_key)

    async def _fake_probe(
        provider_code: str,
        *,
        api_key: str,
        email: str | None,
        base_url: str | None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, object]:
        assert api_key == "my_ultra_secret_openalex_key_4321"
        return {
            "provider_code": provider_code,
            "ok": True,
            "status_code": 200,
            "latency_ms": 42,
            "message": "Koneksi OpenAlex terverifikasi (HTTP 200).",
        }

    monkeypatch.setattr(
        provider_config_service, "probe_provider_connection", _fake_probe
    )

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'probe.db').as_posix()}"
    app = create_app(
        database_url=db_url, storage_dir=tmp_path / "uploads", seed_demo=False
    )

    with TestClient(app) as client:
        tok = client.post(
            "/v1/auth/better-auth/exchange",
            headers={
                "X-Better-Auth-Bridge": _make_bridge_jwt(
                    secret=bridge_key,
                    sub="ba_probe_u1",
                    email="probe@kampus.ac.id",
                    name="Probe User",
                )
            },
        ).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}

        assert (
            client.post(
                "/v1/admin/providers/openalex",
                headers=h,
                json={
                    "enabled": True,
                    "api_key": "my_ultra_secret_openalex_key_4321",
                },
            ).status_code
            == 200
        )

        probe_r = client.post("/v1/admin/providers/openalex/test", headers=h)
        assert probe_r.status_code == 200
        assert probe_r.json()["ok"] is True
        assert "my_ultra_secret_openalex_key_4321" not in probe_r.text


def test_production_fail_closed_secrets_and_demo_auth_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.core.config import Settings, settings
    from verikarya_api.main import create_app

    # Production MUST reject missing/short, CHANGE_ME placeholder, or duplicate secrets
    strong_jwt = secrets.token_urlsafe(36)
    strong_kms = secrets.token_urlsafe(36)
    strong_bridge = secrets.token_urlsafe(36)
    short_val = "x" * 5
    placeholder_val = "CHANGE_ME_" + secrets.token_urlsafe(32)

    with pytest.raises(ValueError, match="VERIKARYA_JWT_SECRET"):
        Settings(
            env="production",
            jwt_secret=short_val,
            kms_master_key=strong_kms,
            auth_bridge_secret=strong_bridge,
        )
    with pytest.raises(ValueError, match="VERIKARYA_KMS_MASTER_KEY"):
        Settings(
            env="production",
            jwt_secret=strong_jwt,
            kms_master_key=short_val,
            auth_bridge_secret=strong_bridge,
        )
    with pytest.raises(ValueError, match="VERIKARYA_AUTH_BRIDGE_SECRET"):
        Settings(
            env="production",
            jwt_secret=strong_jwt,
            kms_master_key=strong_kms,
            auth_bridge_secret=short_val,
        )
    with pytest.raises(ValueError, match="placeholder"):
        Settings(
            env="production",
            jwt_secret=placeholder_val,
            kms_master_key=strong_kms,
            auth_bridge_secret=strong_bridge,
        )
    with pytest.raises(ValueError, match="distinct"):
        Settings(
            env="production",
            jwt_secret=strong_jwt,
            kms_master_key=strong_jwt,
            auth_bridge_secret=strong_bridge,
        )

    # Disabling enable_demo_auth blocks /v1/auth/demo-session even in dev
    monkeypatch.setattr(settings, "enable_demo_auth", False)
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'no_demo.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")
    with TestClient(app) as client:
        assert client.post("/v1/auth/demo-session?role=instructor").status_code == 403


def test_audit_hardening_ssrf_nat64_operator_env_isolation_and_repr_redaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.core.config import Settings, settings
    from verikarya_api.core.security import validate_outbound_url_async
    from verikarya_api.main import create_app
    from verikarya_api.services.provider_config_service import ResolvedTenantProviderKeys

    # H3: Block IPv6 NAT64, SIIT, trailing-dot localhost, and hex/integer IPs
    async def _assert_blocked(url: str) -> None:
        with pytest.raises(ValueError):
            await validate_outbound_url_async(url, resolve_dns=False)

    for bad_url in (
        "https://[64:ff9b::169.254.169.254]/latest/meta-data",
        "https://[::ffff:0:127.0.0.1]/admin",
        "https://localhost./oai",
        "https://metadata.google.internal./computeMetadata",
        "https://0x7f000001/oai",
        "https://2130706433/oai",
    ):
        asyncio.run(_assert_blocked(bad_url))

    # H6: repr() of Settings & ResolvedTenantProviderKeys NEVER exposes secrets or DB URLs
    dyn_pg = f"PgPass_{secrets.token_hex(8)}"
    dyn_jwt = secrets.token_urlsafe(36)
    dyn_kms = secrets.token_urlsafe(36)
    dyn_bridge = secrets.token_urlsafe(36)
    s_obj = Settings(
        env="development",
        database_url=f"postgresql+asyncpg://user:{dyn_pg}@db:5432/vk",
        jwt_secret=dyn_jwt,
        kms_master_key=dyn_kms,
        auth_bridge_secret=dyn_bridge,
    )
    assert dyn_pg not in repr(s_obj)
    assert dyn_jwt not in repr(s_obj)
    assert dyn_kms not in repr(s_obj)

    r_keys = ResolvedTenantProviderKeys(
        openalex_api_key="oa_secret_never_in_repr",
        serper_api_key="serper_secret_never_in_repr",
        gptzero_api_key="gz_secret_never_in_repr",
    )
    assert "oa_secret_never_in_repr" not in repr(r_keys)
    assert "serper_secret_never_in_repr" not in repr(r_keys)
    assert "gz_secret_never_in_repr" not in repr(r_keys)

    # H2 & M5: Better Auth 'owner' CANNOT read operator .env keys, probe .env keys,
    # seed global OAI repos, and legacy /register CANNOT join a personal 'user-*' workspace
    bridge_key = secrets.token_urlsafe(36)
    monkeypatch.setattr(settings, "auth_bridge_secret", bridge_key)
    monkeypatch.setattr(settings, "copyleaks_api_key", "op_env_secret_cp_9999")
    monkeypatch.setattr(settings, "copyleaks_email", "operator-private@corp.internal")
    monkeypatch.setattr(settings, "serper_api_key", "op_env_secret_serper_8888")

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'h2_guard.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads", seed_demo=False)
    with TestClient(app) as client:
        ex = client.post(
            "/v1/auth/better-auth/exchange",
            headers={
                "X-Better-Auth-Bridge": _make_bridge_jwt(
                    secret=bridge_key,
                    sub="ba_public_owner_1",
                    email="public.user@example.org",
                    name="Public Owner",
                )
            },
        )
        assert ex.status_code == 200
        tok = ex.json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}

        # Operator .env emails & masked keys MUST NOT leak into non-admin catalog
        cat = client.get("/v1/admin/providers/catalog", headers=h)
        assert cat.status_code == 200
        assert "operator-private@corp.internal" not in cat.text
        assert "9999" not in cat.text
        assert "8888" not in cat.text

        # Non-admin CANNOT probe operator .env key without saving own key first
        probe = client.post("/v1/admin/providers/serper/test", headers=h)
        assert probe.status_code == 200
        assert probe.json()["ok"] is False
        assert probe.json()["status_code"] == 400

        # Non-admin 'owner' CANNOT mutate global OAI seeds (403)
        assert client.post("/v1/admin/oai-repositories/seed-indonesia", headers=h).status_code == 403

        # Legacy /v1/auth/register CANNOT join personal 'user-*' tenant slug (403)
        reg = client.post(
            "/v1/auth/register",
            json={
                "email": "intruder@example.org",
                "full_name": "Intruder",
                "password": "StrongPassword123!",
                "tenant_slug": "user-abcdef123456",
            },
        )
        assert reg.status_code == 403


def test_public_repository_hygiene_gitignore_and_zero_leaked_keys() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for required_rule in (
        ".env",
        "*.db",
        "*.sqlite",
        ".dev_kms.key",
        "services/api/data/",
        "apps/web/data/",
        "exports/",
    ):
        assert required_rule in gitignore, f"Missing .gitignore rule: {required_rule}"

    assert (REPO_ROOT / "SECURITY.md").exists()
    assert (REPO_ROOT / "infra" / "env.template.txt").exists()

    # Scan production source files for real provider secret key prefixes
    secret_re = re.compile(
        r"(?:sk-proj-[A-Za-z0-9_\-]{20,}|tvly-[A-Za-z0-9_\-]{20,}|BSA[A-Za-z0-9_\-]{24,}|AIza[0-9A-Za-z_\-]{30,}|ghp_[A-Za-z0-9]{30,})"
    )
    scan_roots = [
        REPO_ROOT / "services" / "api" / "src",
        REPO_ROOT / "packages",
        REPO_ROOT / "apps" / "web" / "src",
    ]
    for root in scan_roots:
        for path in root.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".js", ".mjs"}:
                content = path.read_text(encoding="utf-8", errors="ignore")
                assert not secret_re.search(content), f"Potential secret found in {path}"
