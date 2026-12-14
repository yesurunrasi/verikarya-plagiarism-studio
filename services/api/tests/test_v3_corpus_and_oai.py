"""TDD tests for Phase 2: corpus_chunks GIN/UU Hak Cipta, OA Hydrator v2, OAI-PMH Anti-XXE, & Admin API."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import httpx
import pytest
from reportlab.pdfgen import canvas as rl_canvas
from similarity_core.models import CorpusCandidate
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


def test_oai_harvester_parses_records_paginates_and_blocks_xxe_and_ssrf() -> None:
    from oai_harvester import (
        OaiHarvesterClient,
        chunk_text_for_corpus,
        parse_oai_list_records_xml,
    )

    # 1. XXE payload MUST NOT resolve external entities or read local files
    xxe_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <!DOCTYPE foo [ <!ENTITY xxe SYSTEM "file:///etc/passwd"> ]>
    <OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords>
        <record>
          <header><identifier>oai:kampus.ac.id:1</identifier><datestamp>2026-01-10</datestamp></header>
          <metadata>
            <oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
                       xmlns:dc="http://purl.org/dc/elements/1.1/">
              <dc:title>&xxe; Analisis Sistem Informasi Kampus</dc:title>
              <dc:description>Penelitian implementasi basis data relasional pada perguruan tinggi nasional secara terukur.</dc:description>
              <dc:identifier>https://repository.kampus.ac.id/123</dc:identifier>
              <dc:rights>All rights reserved</dc:rights>
            </oai_dc:dc>
          </metadata>
        </record>
      </ListRecords>
    </OAI-PMH>"""
    records, token = parse_oai_list_records_xml(xxe_xml)
    assert len(records) == 1
    assert "root:" not in records[0].title
    assert token is None
    assert records[0].license_class == "FAIR_USE_EXCERPT"

    # 2. UU Hak Cipta 28/2014 chunker enforces <= 500 chars for FAIR_USE_EXCERPT vs full for OPEN_ACCESS_CC
    long_text = " ".join(f"penelitian{i}akademik" for i in range(420))
    fair_chunks = chunk_text_for_corpus(long_text, license_class="FAIR_USE_EXCERPT")
    assert len(fair_chunks) >= 2
    assert all(len(c.chunk_text or "") <= 500 for c in fair_chunks)
    assert all(len(c.winnowing_hashes) > 0 for c in fair_chunks)

    cc_chunks = chunk_text_for_corpus(long_text, license_class="OPEN_ACCESS_CC")
    assert any(len(c.chunk_text or "") > 500 for c in cc_chunks)

    # Short tail chunk uses deterministic blake2b fallback without AttributeError
    short_chunks_1 = chunk_text_for_corpus("tiga kata pendek")
    short_chunks_2 = chunk_text_for_corpus("tiga kata pendek")
    assert len(short_chunks_1) == 1
    assert short_chunks_1[0].winnowing_hashes == short_chunks_2[0].winnowing_hashes

    # 3. Async OAI client follows resumptionToken & blocks SSRF redirect to 169.254.169.254
    page_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal page_calls
        url_str = str(request.url)
        if "evil-redir" in url_str:
            return httpx.Response(
                302, headers={"location": "http://169.254.169.254/latest/meta-data/"}
            )
        if "verb=Identify" in url_str:
            return httpx.Response(
                200,
                content=(
                    b'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
                    b"<Identify><repositoryName>Repo Universitas Uji</repositoryName></Identify>"
                    b"</OAI-PMH>"
                ),
            )
        page_calls += 1
        if page_calls == 1:
            return httpx.Response(
                200,
                content=b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
                  <ListRecords>
                    <record>
                      <header><identifier>oai:u:1</identifier><datestamp>2026-05-01</datestamp></header>
                      <metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
                        <dc:title>Skripsi Pertama Pengembangan Sistem Informasi Akademik</dc:title>
                        <dc:description>Implementasi metode pengembangan perangkat lunak terstruktur pada repositori tugas akhir mahasiswa di fakultas ilmu komputer.</dc:description>
                        <dc:identifier>https://eprints.kampus.ac.id/1/</dc:identifier>
                        <dc:rights>CC-BY 4.0 Open Access</dc:rights>
                      </oai_dc:dc></metadata>
                    </record>
                    <resumptionToken>tok-page-2</resumptionToken>
                  </ListRecords>
                </OAI-PMH>""",
            )
        return httpx.Response(
            200,
            content=b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
              <ListRecords>
                <record>
                  <header><identifier>oai:u:2</identifier><datestamp>2026-05-02</datestamp></header>
                  <metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
                    <dc:title>Skripsi Kedua Evaluasi Keamanan Aplikasi Web</dc:title>
                    <dc:description>Pengujian kerentanan aplikasi web modern menggunakan standar OWASP dan validasi kontrol akses berbasis peran.</dc:description>
                    <dc:identifier>https://eprints.kampus.ac.id/2/</dc:identifier>
                  </oai_dc:dc></metadata>
                </record>
              </ListRecords>
            </OAI-PMH>""",
        )

    async def _guard(url: str) -> str:
        from urllib.parse import urlparse

        p = urlparse(url)
        if p.hostname in ("169.254.169.254", "127.0.0.1", "localhost"):
            raise ValueError("SSRF blocked")
        return url

    async def _run() -> None:
        client = OaiHarvesterClient(
            url_validator=_guard,
            polite_delay_seconds=0.0,
            transport=httpx.MockTransport(handler),
        )
        ident = await client.identify("https://eprints.kampus.ac.id/cgi/oai2")
        assert ident == "Repo Universitas Uji"

        recs, next_tok = await client.list_records(
            "https://eprints.kampus.ac.id/cgi/oai2", max_records=10
        )
        assert len(recs) == 2
        assert recs[0].license_class == "OPEN_ACCESS_CC"
        assert next_tok is None

        with pytest.raises(ValueError, match="SSRF"):
            await client.identify("https://evil-redir.ac.id/cgi/oai2")

    asyncio.run(_run())


def test_oa_hydrator_v2_extracts_citation_pdf_url_uses_trafilatura_and_persists_db_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.infrastructure import oa_hydrator
    from verikarya_api.infrastructure.database import (
        create_engine_for_url,
        init_db_schema,
    )

    oa_hydrator.clear_hydration_cache()

    pdf_buf = io.BytesIO()
    c = rl_canvas.Canvas(pdf_buf)
    c.setFont("Helvetica", 11)
    c.drawString(
        72,
        740,
        "Hidrasi otomatis melalui meta citation_pdf_url berhasil mengekstrak naskah penuh jurnal OJS.",
    )
    c.drawString(
        72,
        715,
        "Metode penelitian eksperimental pada repositori ilmiah perguruan tinggi Indonesia tahun 2026.",
    )
    c.save()
    valid_pdf = pdf_buf.getvalue()

    ojs_landing_html = (
        b"<!DOCTYPE html><html><head>"
        b'<meta name="citation_title" content="Jurnal OJS Integritas Akademik"/>'
        b'<meta name="citation_pdf_url" content="https://ejournal.kampus.ac.id/article/download/77/99"/>'
        b"</head><body><article><p>Abstrak artikel jurnal ilmiah mengenai deteksi plagiarisme "
        b"berbasis sidik jari digital dan repositori terbuka nasional.</p></article></body></html>"
    )

    async def _allow_public(
        url: str,
        allowed_hosts: frozenset[str] | None = None,
        allow_http_hosts: frozenset[str] | None = None,
    ) -> str:
        from urllib.parse import urlparse

        if urlparse(url).hostname in ("127.0.0.1", "169.254.169.254"):
            raise ValueError("Blocked SSRF")
        return url

    monkeypatch.setattr(oa_hydrator, "validate_outbound_url_async", _allow_public)

    hits = {"html": 0, "pdf": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if u.endswith("/article/view/77"):
            hits["html"] += 1
            return httpx.Response(
                200, content=ojs_landing_html, headers={"content-type": "text/html"}
            )
        if u.endswith("/article/download/77/99"):
            hits["pdf"] += 1
            return httpx.Response(
                200, content=valid_pdf, headers={"content-type": "application/pdf"}
            )
        return httpx.Response(404)

    cand = CorpusCandidate(
        corpus_id="ojs-landing-1",
        title="Jurnal OJS Integritas Akademik",
        domain="ejournal.kampus.ac.id",
        source_category="PUBLICATION",
        source_url="https://ejournal.kampus.ac.id/article/view/77",
        full_text="Jurnal OJS Integritas Akademik. Cuplikan pendek.",
        oa_pdf_url=None,
    )

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'hcache.db').as_posix()}"

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            maker = async_sessionmaker(bind=eng, expire_on_commit=False, class_=AsyncSession)
            async with maker() as sess:
                res1 = await oa_hydrator.hydrate_web_html_candidates(
                    [cand],
                    db_session=sess,
                    transport=httpx.MockTransport(handler),
                )
            assert hits["html"] == 1
            assert hits["pdf"] == 1
            assert "citation_pdf_url berhasil mengekstrak" in res1[0].full_text

            # Clear RAM LRU cache -> second call MUST hit persistent DB hydration_cache (0 extra HTTP!)
            oa_hydrator.clear_hydration_cache()
            async with maker() as sess:
                res2 = await oa_hydrator.hydrate_web_html_candidates(
                    [cand],
                    db_session=sess,
                    transport=httpx.MockTransport(handler),
                )
            assert hits["html"] == 1
            assert hits["pdf"] == 1
            assert "citation_pdf_url berhasil mengekstrak" in res2[0].full_text
        finally:
            await eng.dispose()

    asyncio.run(_run())


def test_corpus_chunks_repo_indexes_and_isolates_tenants(tmp_path: Path) -> None:
    from similarity_core import compute_winnowing_hashes, tokenize_document

    from verikarya_api.infrastructure.database import (
        create_engine_for_url,
        init_db_schema,
    )
    from verikarya_api.infrastructure.models import Tenant
    from verikarya_api.repositories.corpus_repo import (
        index_corpus_document,
        query_candidates_via_chunks,
    )

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'chunks.db').as_posix()}"
    alpha_private_text = (
        "Algoritma khusus rahasia milik universitas alpha untuk optimasi jadwal "
        "praktikum laboratorium komputasi terdistribusi generasi terbaru tahun 2026 "
        "dengan efisiensi alokasi ruang kuliah otomatis."
    )
    public_text = (
        "Repositori terbuka nasional Indonesia menyediakan akses publik skripsi "
        "penelitian sistem informasi manajemen akademik berbasis standar web modern."
    )

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            maker = async_sessionmaker(bind=eng, expire_on_commit=False, class_=AsyncSession)
            async with maker() as sess:
                sess.add(Tenant(id="t-alpha", slug="alpha", name="Univ Alpha"))
                sess.add(Tenant(id="t-beta", slug="beta", name="Univ Beta"))
                await sess.commit()

            async with maker() as sess:
                await index_corpus_document(
                    sess,
                    tenant_id="t-alpha",
                    source_category="STUDENT_PAPER",
                    title="Skripsi Privat Alpha",
                    domain="repo.alpha.ac.id",
                    full_text=alpha_private_text,
                )
                await index_corpus_document(
                    sess,
                    tenant_id=None,
                    source_category="PUBLICATION",
                    title="Artikel OA Nasional",
                    domain="neliti.com",
                    full_text=public_text,
                )
                await sess.commit()

            q_hashes_alpha = {
                h for h, _ in compute_winnowing_hashes(tokenize_document(alpha_private_text))
            }
            async with maker() as sess:
                # Tenant Alpha finds its own private thesis via chunks
                hits_a = await query_candidates_via_chunks(
                    sess, tenant_id="t-alpha", query_hashes=q_hashes_alpha
                )
                assert any(c.title == "Skripsi Privat Alpha" for c in hits_a)

                # Tenant Beta MUST get 0 private rows belonging to Tenant Alpha!
                hits_b = await query_candidates_via_chunks(
                    sess, tenant_id="t-beta", query_hashes=q_hashes_alpha
                )
                assert not any(c.title == "Skripsi Privat Alpha" for c in hits_b)
        finally:
            await eng.dispose()

    asyncio.run(_run())


def test_admin_oai_and_encrypted_provider_config_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from verikarya_api.main import create_app

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'admin_oai.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")

    with TestClient(app) as client:
        tok_inst = client.post("/v1/auth/demo-session?role=instructor").json()["access_token"]
        tok_stu = client.post("/v1/auth/demo-session?role=student").json()["access_token"]
        h_inst = {"Authorization": f"Bearer {tok_inst}"}
        h_stu = {"Authorization": f"Bearer {tok_stu}"}

        # Student forbidden from managing providers or OAI repositories (403)
        assert (
            client.post(
                "/v1/admin/providers/copyleaks",
                headers=h_stu,
                json={"enabled": True, "api_key": "secret-12345678", "email": "a@b.edu"},
            ).status_code
            == 403
        )

        # Instructor stores encrypted credentials -> response NEVER returns plaintext key!
        p_res = client.post(
            "/v1/admin/providers/copyleaks",
            headers=h_inst,
            json={
                "enabled": True,
                "api_key": "cp_live_supersecret_9876",
                "email": "integrity@univ-nusantara.ac.id",
            },
        )
        assert p_res.status_code == 200
        p_body = p_res.json()
        assert p_body["provider_code"] == "copyleaks"
        assert p_body["enabled"] is True
        assert p_body["key_masked"] == "****9876"
        assert "cp_live_supersecret_9876" not in str(p_body)

        # List providers returns masked status only
        list_res = client.get("/v1/admin/providers", headers=h_inst)
        assert list_res.status_code == 200
        assert any(r["provider_code"] == "copyleaks" for r in list_res.json())
        assert "cp_live_supersecret_9876" not in list_res.text

        # Register OAI repository blocks SSRF URL (127.0.0.1 -> 422/400)
        bad_oai = client.post(
            "/v1/admin/oai-repositories",
            headers=h_inst,
            json={
                "name": "Evil Local Repo",
                "oai_base_url": "https://127.0.0.1/oai",
                "software_type": "eprints",
                "verify_identify": False,
            },
        )
        assert bad_oai.status_code in (400, 422)

        # Register valid HTTPS Indonesian OAI repo succeeds (201)
        ok_oai = client.post(
            "/v1/admin/oai-repositories",
            headers=h_inst,
            json={
                "name": "Repositori EPrints Universitas Nusantara",
                "oai_base_url": "https://eprints.univ-nusantara.ac.id/cgi/oai2",
                "software_type": "eprints",
                "verify_identify": False,
                "is_global": True,  # Instructor cannot escalate to global repo
            },
        )
        assert ok_oai.status_code == 201
        assert ok_oai.json()["domain"] == "eprints.univ-nusantara.ac.id"

        # Seed curated Indonesian OAI repositories works cleanly
        seed_res = client.post("/v1/admin/oai-repositories/seed-indonesia", headers=h_inst)
        assert seed_res.status_code == 200
        assert seed_res.json()["inserted"] >= 10
