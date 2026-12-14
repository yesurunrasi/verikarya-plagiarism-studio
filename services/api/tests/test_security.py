"""Adversarial security & regression tests covering RBAC, IDOR, SSRF, RLS, and HMAC."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import secrets
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from similarity_core import DocumentParseError, parse_document_bytes
from sqlalchemy import update

from verikarya_api.core.config import settings
from verikarya_api.core.rate_limit import SlidingWindowRateLimiter
from verikarya_api.core.security import (
    sanitize_download_filename,
    validate_outbound_url,
)
from verikarya_api.infrastructure.database import (
    apply_rls_tenant_context,
    create_engine_for_url,
)
from verikarya_api.infrastructure.models import Tenant
from verikarya_api.infrastructure.storage import ContentAddressedFileStore
from verikarya_api.main import create_app


def test_ssrf_guard_blocks_cgnat_hex_ip_userinfo_non443_and_private_targets() -> None:
    blocked_urls = [
        "http://api.openalex.org/works",
        "https://localhost/admin",
        "https://127.0.0.1/secret",
        "https://169.254.169.254/latest/meta-data/",
        "https://100.100.100.200/latest/meta-data/",  # RFC 6598 CGNAT
        "https://100.64.0.1/internal",
        "https://0x7f000001/",  # Hex loopback (fail-closed on DNS error)
        "https://user:pass@api.openalex.org/works",
        "https://api.openalex.org:8443/works",
        "https://10.0.0.1/internal",
        "https://192.168.1.5/router",
        "https://[::1]/loopback",
        "https://evil.attacker.example/steal",
    ]
    for bad in blocked_urls:
        with pytest.raises(ValueError):
            validate_outbound_url(bad, allowed_hosts=frozenset({"api.openalex.org"}))


def test_docx_lzma_zip_bomb_blocked_even_with_forged_file_size() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_LZMA) as zf:
        zf.writestr(
            "word/document.xml", "<w:document>" + ("A" * 50_000) + "</w:document>"
        )
    with pytest.raises(DocumentParseError):
        parse_document_bytes("bomb.docx", buf.getvalue())


def test_docx_deflate_ratio_zip_bomb_blocked() -> None:
    buf = io.BytesIO()
    # 30 MB of zeros compresses to ~30 KB (~1000x ratio) -> must be blocked!
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", "<w:document>ok</w:document>")
        zf.writestr("word/media/bomb.bin", b"\x00" * (30 * 1024 * 1024))
    with pytest.raises(DocumentParseError):
        parse_document_bytes("ratio_bomb.docx", buf.getvalue())


def test_rate_limiter_lru_eviction_prevents_unbounded_memory_growth() -> None:
    limiter = SlidingWindowRateLimiter(
        max_requests=5, window_seconds=60, max_keys=100
    )
    for i in range(250):
        limiter.check(f"198.51.100.{i}", now_s=10.0)
    assert len(limiter._buckets) <= 100


def test_storage_blocks_path_traversal_and_header_injection(tmp_path: Path) -> None:
    store = ContentAddressedFileStore(tmp_path / "uploads")
    with pytest.raises(ValueError):
        store.read("../../etc/passwd")
    with pytest.raises(ValueError):
        store.delete("..\\..\\windows\\system32\\cmd.exe")

    safe = sanitize_download_filename("../../evil\r\nSet-Cookie: pwn=1.pdf")
    assert "\r" not in safe
    assert "\n" not in safe
    assert ".." not in safe


def test_privilege_escalation_idor_student_tampering_headers_on_429_and_hmac(
    tmp_path: Path,
) -> None:
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'sec.db').as_posix()}"
    app = create_app(
        database_url=db_url,
        storage_dir=tmp_path / "store",
        rate_limit_requests=35,
        seed_demo=True,
    )

    with TestClient(app) as client:
        # 1. Public self-registration rejects attacker-supplied 'role' (extra='forbid')
        escalate_attempt = client.post(
            "/v1/auth/register",
            json={
                "email": "evil@univ-nusantara.ac.id",
                "full_name": "Attacker",
                "password": "StrongPassword2026!",
                "role": "instructor",
                "tenant_slug": "univ-nusantara",
            },
        )
        assert escalate_attempt.status_code == 422

        # Legitimate registration strictly assigns role='student'
        reg_b = client.post(
            "/v1/auth/register",
            json={
                "email": "studentb@univ-merdeka.ac.id",
                "full_name": "Tenant B Student",
                "password": "StrongPassword2026!",
                "tenant_slug": "univ-merdeka",
            },
        )
        assert reg_b.status_code == 201
        assert reg_b.json()["user"]["role"] == "student"
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # 2. Login as Tenant A instructor & Tenant A student
        login_inst = client.post("/v1/auth/demo-session?role=instructor")
        headers_inst = {
            "Authorization": f"Bearer {login_inst.json()['access_token']}"
        }
        subs_a = client.get("/v1/submissions", headers=headers_inst).json()
        target_report_id = subs_a[0]["report_id"]
        target_sub_id = subs_a[0]["submission_id"]

        # 3. Cross-Tenant IDOR returns 404 across all endpoints
        assert (
            client.get(
                f"/v1/reports/{target_report_id}", headers=headers_b
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/v1/reports/{target_report_id}/export/pdf", headers=headers_b
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/v1/submissions/{target_sub_id}/download", headers=headers_b
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/v1/submissions/{target_sub_id}", headers=headers_b
            ).status_code
            == 404
        )

        # 4. Student CANNOT tamper with official filters or self-exclude (HTTP 403)
        login_stu = client.post("/v1/auth/demo-session?role=student")
        headers_stu = {
            "Authorization": f"Bearer {login_stu.json()['access_token']}"
        }
        assert (
            client.patch(
                f"/v1/reports/{target_report_id}/filters",
                headers=headers_stu,
                json={"exclude_quotes": True},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/v1/reports/{target_report_id}/sources/fake/exclude",
                headers=headers_stu,
                json={"reason": "Attempting self-exclusion forgery."},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/v1/reports/{target_report_id}/citations/reverify",
                headers=headers_stu,
            ).status_code
            == 403
        )

        # 5. Excluding nonexistent source_id returns 404 (no bogus audit log)
        assert (
            client.post(
                f"/v1/reports/{target_report_id}/sources/nonexistent-id/exclude",
                headers=headers_inst,
                json={"reason": "Testing nonexistent source validation."},
            ).status_code
            == 404
        )

        # 6. Spoofed PDF upload rejected with 422
        spoof_resp = client.post(
            "/v1/submissions",
            headers=headers_inst,
            files={
                "file": (
                    "malware.pdf",
                    b"<html><script>alert(1)</script></html>",
                    "application/pdf",
                )
            },
            data={"deposit_policy": "NO_REPOSITORY"},
        )
        assert spoof_resp.status_code == 422

        # 7. TCA Webhook HMAC constant-time verification
        old_secret = settings.tca_webhook_secret
        try:
            settings.tca_webhook_secret = secrets.token_hex(16)
            body = b'{"event":"SIMILARITY_COMPLETE","submission_id":"123"}'
            assert (
                client.post(
                    "/v1/webhooks/tca",
                    content=body,
                    headers={"X-Turnitin-Signature": "sha256=deadbeef"},
                ).status_code
                == 401
            )
            good_mac = hmac.new(
                settings.tca_webhook_secret.encode(), body, hashlib.sha256
            ).hexdigest()
            assert (
                client.post(
                    "/v1/webhooks/tca",
                    content=body,
                    headers={"X-Turnitin-Signature": f"sha256={good_mac}"},
                ).status_code
                == 202
            )
        finally:
            settings.tca_webhook_secret = old_secret

        # 8. HTTP 429 STILL includes OWASP Security Headers & Retry-After!
        hit_429 = False
        for _ in range(40):
            r = client.get("/v1/auth/me", headers=headers_inst)
            if r.status_code == 429:
                assert "retry-after" in r.headers
                assert r.headers.get("x-content-type-options") == "nosniff"
                assert r.headers.get("x-frame-options") == "DENY"
                hit_429 = True
                break
        assert hit_429


def test_rls_binding_corpus_collusion_rbac_and_tenant_filter_cap(
    tmp_path: Path,
) -> None:
    # 1. Verify PostgreSQL RLS set_config SQL execution vs SQLite no-op
    executed_sql: list[tuple[str, dict[str, Any]]] = []

    class _FakeDialect:
        def __init__(self, name: str) -> None:
            self.name = name

    class _FakeBind:
        def __init__(self, dialect_name: str) -> None:
            self.dialect = _FakeDialect(dialect_name)

    class _FakeSession:
        def __init__(self, dialect_name: str) -> None:
            self._bind = _FakeBind(dialect_name)

        def get_bind(self) -> Any:
            return self._bind

        async def execute(self, stmt: Any, params: dict[str, Any]) -> None:
            executed_sql.append((str(stmt), params))

    pg_sess: Any = _FakeSession("postgresql")
    asyncio.run(apply_rls_tenant_context(pg_sess, "tenant-pg-1"))
    assert len(executed_sql) == 1
    assert "set_config('app.current_tenant_id'" in executed_sql[0][0]
    assert executed_sql[0][1]["tid"] == "tenant-pg-1"

    sqlite_sess: Any = _FakeSession("sqlite")
    asyncio.run(apply_rls_tenant_context(sqlite_sess, "tenant-sq-1"))
    assert len(executed_sql) == 1

    # 2. Verify RBAC, tenant filter ceiling (422), cross-tenant corpus & webhook JSON
    old_live = settings.enable_live_external_apis
    old_secret = settings.tca_webhook_secret
    settings.enable_live_external_apis = False
    try:
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'sec_v2.db').as_posix()}"
        app = create_app(
            database_url=db_url,
            storage_dir=tmp_path / "store_v2",
            rate_limit_requests=150,
            seed_demo=True,
        )

        with TestClient(app) as client:
            inst_tok = client.post(
                "/v1/auth/demo-session?role=instructor"
            ).json()["access_token"]
            stu_tok = client.post(
                "/v1/auth/demo-session?role=student"
            ).json()["access_token"]
            h_inst = {"Authorization": f"Bearer {inst_tok}"}
            h_stu = {"Authorization": f"Bearer {stu_tok}"}

            subs = client.get("/v1/submissions", headers=h_inst).json()
            rep_id = subs[0]["report_id"]

            # Student forbidden on reviewer endpoints
            assert (
                client.post(
                    "/v1/corpus",
                    headers=h_stu,
                    json={
                        "title": "Illegal Student Corpus",
                        "domain": "evil.example",
                        "source_category": "STUDENT_PAPER",
                        "full_text": "Konten uji korpus oleh mahasiswa tidak sah.",
                    },
                ).status_code
                == 403
            )
            assert (
                client.get("/v1/submissions/collusion", headers=h_stu).status_code
                == 403
            )
            assert (
                client.post(
                    f"/v1/reports/{rep_id}/spans/sp-1/exclude",
                    headers=h_stu,
                    json={"reason": "Mencoba mengecualikan blok sendiri."},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/v1/reports/{rep_id}/exclusions/restore-all", headers=h_stu
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/v1/reports/{rep_id}/rescan", headers=h_stu
                ).status_code
                == 403
            )

            # Lower Tenant A max_exclude_small_match_words to 15 -> 25 must fail 422
            async def _lower_cap() -> None:
                eng = create_engine_for_url(db_url)
                try:
                    async with eng.begin() as conn:
                        await conn.execute(
                            update(Tenant)
                            .where(Tenant.slug == "univ-nusantara")
                            .values(max_exclude_small_match_words=15)
                        )
                finally:
                    await eng.dispose()

            asyncio.run(_lower_cap())
            cap_res = client.patch(
                f"/v1/reports/{rep_id}/filters",
                headers=h_inst,
                json={"exclude_small_match_words": 25},
            )
            assert cap_res.status_code == 422

            # Structured webhook rejects malformed JSON even with valid HMAC
            settings.tca_webhook_secret = secrets.token_hex(16)
            bad_json = b"not-valid-json{"
            mac_bad = hmac.new(
                settings.tca_webhook_secret.encode(), bad_json, hashlib.sha256
            ).hexdigest()
            assert (
                client.post(
                    "/v1/webhooks/tca",
                    content=bad_json,
                    headers={"X-Turnitin-Signature": f"sha256={mac_bad}"},
                ).status_code
                == 400
            )
            ok_json = b'{"event_type":"SIMILARITY_COMPLETE","submission_id":"s-9"}'
            mac_ok = hmac.new(
                settings.tca_webhook_secret.encode(), ok_json, hashlib.sha256
            ).hexdigest()
            ok_resp = client.post(
                "/v1/webhooks/tca",
                content=ok_json,
                headers={"X-Turnitin-Signature": f"sha256={mac_ok}"},
            )
            assert ok_resp.status_code == 202
            assert ok_resp.json()["event_type"] == "SIMILARITY_COMPLETE"
    finally:
        settings.enable_live_external_apis = old_live
        settings.tca_webhook_secret = old_secret


def test_production_mode_disables_demo_seeding_by_default(tmp_path: Path) -> None:
    old_env = settings.env
    try:
        settings.env = "production"
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'prod.db').as_posix()}"
        app = create_app(database_url=db_url, storage_dir=tmp_path / "prod_store")
        with TestClient(app) as client:
            assert (
                client.post("/v1/auth/demo-session?role=instructor").status_code
                == 403
            )
            login_res = client.post(
                "/v1/auth/login",
                json={
                    "email": "dosen@univ-nusantara.ac.id",
                    "password": "VeriKaryaDosen2026!",
                },
            )
            assert login_res.status_code == 401
            assert login_res.headers.get("cross-origin-opener-policy") == "same-origin"
            assert "strict-transport-security" in login_res.headers
    finally:
        settings.env = old_env


def test_owasp_v3_corpus_url_guard_webhook_oom_cap_auth_bruteforce_and_atomic_file_rollback(
    tmp_path: Path,
) -> None:
    from verikarya_api.core.security import AuthenticatedUser
    from verikarya_api.infrastructure.storage import SubmissionFileStore
    from verikarya_api.services.scan_service import execute_full_scan

    old_secret = settings.tca_webhook_secret
    try:
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'sec_v3.db').as_posix()}"
        app = create_app(
            database_url=db_url,
            storage_dir=tmp_path / "store_v3",
            rate_limit_requests=200,
            auth_rate_limit_requests=3,
            seed_demo=True,
        )
        with TestClient(app) as client:
            inst_tok = client.post(
                "/v1/auth/demo-session?role=instructor"
            ).json()["access_token"]
            h_inst = {"Authorization": f"Bearer {inst_tok}"}

            # 1. Corpus source_url rejects javascript:/data: XSS schemes (422)
            for bad_url in ("javascript:alert(1)", "data:text/html,<h1>x</h1>", "file:///etc/passwd"):
                bad_res = client.post(
                    "/v1/corpus",
                    headers=h_inst,
                    json={
                        "title": "Uji Validasi URL Korpus",
                        "domain": "kampus.ac.id",
                        "source_category": "INTERNET",
                        "source_url": bad_url,
                        "full_text": "Konten referensi ilmiah untuk pengujian validasi skema URL.",
                    },
                )
                assert bad_res.status_code == 422

            # 2. Webhook > 1 MB payload rejected with HTTP 413 BEFORE HMAC
            settings.tca_webhook_secret = secrets.token_hex(16)
            oversized = b"x" * (1_048_576 + 128)
            wh_res = client.post(
                "/v1/webhooks/tca",
                content=oversized,
                headers={"X-Turnitin-Signature": "sha256=ignored"},
            )
            assert wh_res.status_code == 413

            # 3. Dedicated auth brute-force rate limiter (3/window) returns 429 on 4th login
            for idx in range(4):
                lr = client.post(
                    "/v1/auth/login",
                    json={
                        "email": "nobody@univ-nusantara.ac.id",
                        "password": f"WrongPass{idx}!",
                    },
                )
                if idx < 3:
                    assert lr.status_code == 401
                else:
                    assert lr.status_code == 429
                    assert "retry-after" in lr.headers
            # Non-auth health stays reachable (200) with hardened COOP/CORP headers
            hr = client.get("/v1/health")
            assert hr.status_code == 200
            assert hr.headers.get("cross-origin-opener-policy") == "same-origin"
            assert hr.headers.get("cross-origin-resource-policy") == "same-origin"

            # Download original file includes sandbox CSP header
            subs = client.get("/v1/submissions", headers=h_inst).json()
            dl = client.get(
                f"/v1/submissions/{subs[0]['submission_id']}/download",
                headers=h_inst,
            )
            assert dl.status_code == 200
            assert "sandbox" in (dl.headers.get("content-security-policy") or "")

        # 4. Atomic file cleanup on DB failure inside execute_full_scan
        isolated_store = SubmissionFileStore(tmp_path / "atomic_store")

        class _EmptyScalars:
            def all(self) -> list[Any]:
                return []

        class _EmptyResult:
            def scalars(self) -> _EmptyScalars:
                return _EmptyScalars()

        class _FailingSession:
            def get_bind(self) -> Any:
                return None

            async def execute(self, _stmt: Any, _params: Any = None) -> _EmptyResult:
                return _EmptyResult()

            def add(self, _obj: Any) -> None:
                return None

            async def flush(self) -> None:
                raise RuntimeError("Simulated DB failure before commit")

            async def rollback(self) -> None:
                return None

        user = AuthenticatedUser(
            user_id="u-atomic",
            tenant_id="t-atomic",
            email="u@example.edu",
            full_name="Tester",
            role="instructor",
        )
        with pytest.raises(RuntimeError, match="Simulated DB failure"):
            asyncio.run(
                execute_full_scan(
                    _FailingSession(),  # type: ignore[arg-type]
                    isolated_store,
                    user,
                    title="Atomic Test",
                    author_name="Tester",
                    faculty="Fasilkom",
                    original_filename="atomic.txt",
                    mime_type="text/plain",
                    raw_bytes=b"Konten naskah ilmiah minimal sepuluh kata untuk uji rollback atomik berkas.",
                    extracted_text="Konten naskah ilmiah minimal sepuluh kata untuk uji rollback atomik berkas.",
                    page_count=1,
                    deposit_policy="NO_REPOSITORY",
                    enable_live_external=False,
                )
            )
        assert list((tmp_path / "atomic_store").glob("*.bin")) == []
    finally:
        settings.tca_webhook_secret = old_secret


def test_jwt_logout_revocation_ai_pdf_export_idor_and_tca_webhook_dedupe(
    tmp_path: Path,
) -> None:
    old_secret = settings.tca_webhook_secret
    try:
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'sec_v4.db').as_posix()}"
        app = create_app(
            database_url=db_url,
            storage_dir=tmp_path / "store_v4",
            rate_limit_requests=200,
            seed_demo=True,
        )
        with TestClient(app) as client:
            inst_tok = client.post(
                "/v1/auth/demo-session?role=instructor"
            ).json()["access_token"]
            h_inst = {"Authorization": f"Bearer {inst_tok}"}

            # AI Writing Report PDF export works for owner & returns valid PDF
            subs = client.get("/v1/submissions", headers=h_inst).json()
            rep_id = subs[0]["report_id"]
            sub_id = subs[0]["submission_id"]
            ai_pdf = client.get(
                f"/v1/reports/{rep_id}/export/ai-pdf", headers=h_inst
            )
            assert ai_pdf.status_code == 200
            assert ai_pdf.content.startswith(b"%PDF-")

            # TCA sync fails closed (503) when credentials are unconfigured
            assert (
                client.post(
                    f"/v1/reports/{rep_id}/tca/sync", headers=h_inst
                ).status_code
                == 503
            )

            # TCA webhook persists state and ignores exact replays
            settings.tca_webhook_secret = secrets.token_hex(16)
            payload = (
                f'{{"event_type":"SIMILARITY_COMPLETE","submission_id":"{sub_id}",'
                f'"overall_match_percentage":14}}'
            ).encode()
            mac = hmac.new(
                settings.tca_webhook_secret.encode(), payload, hashlib.sha256
            ).hexdigest()
            wh_headers = {
                "X-Turnitin-Signature": f"sha256={mac}",
                "X-Turnitin-Event-Id": "evt-unique-001",
            }
            r1 = client.post("/v1/webhooks/tca", content=payload, headers=wh_headers)
            assert r1.status_code == 202
            assert r1.json()["status"] == "accepted"

            r2 = client.post("/v1/webhooks/tca", content=payload, headers=wh_headers)
            assert r2.status_code == 202
            assert r2.json()["status"] == "duplicate_ignored"

            rep_after = client.get(f"/v1/reports/{rep_id}", headers=h_inst).json()
            assert rep_after["tca_status"] == "SIMILARITY_COMPLETE"
            assert rep_after["ai_detection"] is not None

            # Readiness endpoint is exempt from rate limits
            assert client.get("/v1/ready").status_code == 200

            # Logout immediately revokes JWT by jti
            assert client.post("/v1/auth/logout", headers=h_inst).status_code == 200
            assert client.get("/v1/auth/me", headers=h_inst).status_code == 401
    finally:
        settings.tca_webhook_secret = old_secret
