"""TDD tests for Admin API Key Settings panel (catalog, CRUD, runtime resolution, zero-restart)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from fastapi.testclient import TestClient


def test_admin_provider_catalog_crud_and_never_leaks_plaintext(tmp_path: Path) -> None:
    from verikarya_api.main import create_app

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'admin_keys.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")

    with TestClient(app) as client:
        tok_inst = client.post("/v1/auth/demo-session?role=instructor").json()["access_token"]
        tok_stu = client.post("/v1/auth/demo-session?role=student").json()["access_token"]
        h_inst = {"Authorization": f"Bearer {tok_inst}"}
        h_stu = {"Authorization": f"Bearer {tok_stu}"}

        # Student forbidden from viewing provider catalog or deleting keys
        assert client.get("/v1/admin/providers/catalog", headers=h_stu).status_code == 403
        assert client.delete("/v1/admin/providers/openalex", headers=h_stu).status_code == 403

        # Catalog returns all 14 providers with metadata & docs URLs
        cat_r = client.get("/v1/admin/providers/catalog", headers=h_inst)
        assert cat_r.status_code == 200
        cat_items = cat_r.json()
        codes = {item["provider_code"] for item in cat_items}
        for required in ("openalex", "core", "crossref_email", "serper", "exa", "tavily", "brave", "gptzero"):
            assert required in codes

        # Save OpenAlex free key + Serper free key + Crossref polite email (no api_key needed!)
        r_oa = client.post(
            "/v1/admin/providers/openalex",
            headers=h_inst,
            json={"enabled": True, "api_key": "oa_free_key_778899"},
        )
        assert r_oa.status_code == 200
        assert r_oa.json()["key_masked"] == "****8899"
        assert "oa_free_key_778899" not in r_oa.text

        r_serp = client.post(
            "/v1/admin/providers/serper",
            headers=h_inst,
            json={"enabled": True, "api_key": "serper_live_554433"},
        )
        assert r_serp.status_code == 200
        assert r_serp.json()["key_masked"] == "****4433"

        r_cr = client.post(
            "/v1/admin/providers/crossref_email",
            headers=h_inst,
            json={"enabled": True, "email": "peneliti@kampus.ac.id"},
        )
        assert r_cr.status_code == 200
        assert r_cr.json()["email"] == "peneliti@kampus.ac.id"

        # Catalog reflects live tenant_db source without exposing plaintext
        cat_after = client.get("/v1/admin/providers/catalog", headers=h_inst)
        assert cat_after.status_code == 200
        assert "oa_free_key_778899" not in cat_after.text
        assert "serper_live_554433" not in cat_after.text
        by_code = {i["provider_code"]: i for i in cat_after.json()}
        assert by_code["openalex"]["source"] == "tenant_db"
        assert by_code["openalex"]["enabled"] is True
        assert by_code["serper"]["source"] == "tenant_db"
        assert by_code["crossref_email"]["email"] == "peneliti@kampus.ac.id"

        # Toggle enabled=False preserves saved key without requiring re-entry
        r_off = client.post(
            "/v1/admin/providers/serper",
            headers=h_inst,
            json={"enabled": False},
        )
        assert r_off.status_code == 200
        assert r_off.json()["enabled"] is False
        assert r_off.json()["key_masked"] == "****4433"

        # Delete removes stored credential cleanly
        r_del = client.delete("/v1/admin/providers/serper", headers=h_inst)
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] is True


def test_runtime_provider_key_resolution_feeds_corpus_clients_without_restart(
    tmp_path: Path,
) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from verikarya_api.core.crypto import encrypt_provider_credentials
    from verikarya_api.infrastructure.corpus_clients import (
        clear_query_cache,
        fetch_live_tricorpus_candidates,
    )
    from verikarya_api.infrastructure.database import create_engine_for_url, init_db_schema
    from verikarya_api.infrastructure.models import Tenant, TenantProviderConfig
    from verikarya_api.services.provider_config_service import resolve_tenant_provider_keys

    clear_query_cache()
    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'runtime_keys.db').as_posix()}"
    seen_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if "google.serper.dev/search" in u:
            seen_headers["serper"] = request.headers.get("x-api-key", "")
            return httpx.Response(
                200,
                json={
                    "organic": [
                        {
                            "title": "Skripsi Kampus Indonesia via Serper",
                            "link": "https://repository.kampus.ac.id/99",
                            "snippet": "Implementasi sistem informasi manajemen perpustakaan digital.",
                        }
                    ]
                },
            )
        if "api.openalex.org" in u:
            seen_headers["openalex"] = str(request.url)
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"results": [], "message": {"items": []}})

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            maker = async_sessionmaker(bind=eng, expire_on_commit=False, class_=AsyncSession)
            async with maker() as sess:
                sess.add(Tenant(id="t-keys", slug="keys-univ", name="Univ Keys"))
                c1, n1 = encrypt_provider_credentials(
                    {"api_key": "serper_tenant_abc123"}, tenant_id="t-keys"
                )
                c2, n2 = encrypt_provider_credentials(
                    {"api_key": "oa_tenant_xyz789"}, tenant_id="t-keys"
                )
                c3, n3 = encrypt_provider_credentials(
                    {"api_key": "", "email": "polite@univ-keys.ac.id"}, tenant_id="t-keys"
                )
                sess.add(
                    TenantProviderConfig(
                        id="cfg-1",
                        tenant_id="t-keys",
                        provider_code="serper",
                        enabled=True,
                        encrypted_credentials=c1,
                        encryption_nonce=n1,
                    )
                )
                sess.add(
                    TenantProviderConfig(
                        id="cfg-2",
                        tenant_id="t-keys",
                        provider_code="openalex",
                        enabled=True,
                        encrypted_credentials=c2,
                        encryption_nonce=n2,
                    )
                )
                sess.add(
                    TenantProviderConfig(
                        id="cfg-3",
                        tenant_id="t-keys",
                        provider_code="crossref_email",
                        enabled=True,
                        encrypted_credentials=c3,
                        encryption_nonce=n3,
                    )
                )
                await sess.commit()

            async with maker() as sess:
                resolved = await resolve_tenant_provider_keys(sess, "t-keys")
                assert resolved.serper_api_key == "serper_tenant_abc123"
                assert resolved.openalex_api_key == "oa_tenant_xyz789"
                assert resolved.polite_email == "polite@univ-keys.ac.id"

                cands, _ = await fetch_live_tricorpus_candidates(
                    ["sistem informasi manajemen perpustakaan digital"],
                    web_queries=["sistem informasi manajemen perpustakaan digital"],
                    enable_live=True,
                    enable_oa_hydration=False,
                    provider_keys=resolved,
                    transport=httpx.MockTransport(handler),
                )
                assert seen_headers.get("serper") == "serper_tenant_abc123"
                assert "api_key=oa_tenant_xyz789" in seen_headers.get("openalex", "")
                assert any(c.domain == "repository.kampus.ac.id" for c in cands)
        finally:
            await eng.dispose()

    asyncio.run(_run())
