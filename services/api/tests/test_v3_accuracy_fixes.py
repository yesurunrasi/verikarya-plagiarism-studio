"""TDD tests for WP-1.2 (6 critical accuracy/RLS/offset fixes) & WP-1.3 (2-pass planner & Exa/Cache)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from ai_detector import AiProviderConfig, detect_ai_writing_async
from similarity_core import (
    DocumentZone,
    FilterConfig,
    RawMatchSpan,
    compute_turnitin_metrics,
    detect_document_zones,
    tokenize_document,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tca_adapter import TcaWebhookEvent

from verikarya_api.core.config import settings


def test_scoring_v2_uses_eligible_words_denominator_while_v1_preserves_archive() -> None:
    # 100 total tokens; tokens [50, 100) are bibliography; [0, 25) matched in body
    zones = [
        DocumentZone(
            zone_type="BIBLIOGRAPHY",
            char_start=300,
            char_end=600,
            token_start=50,
            token_end=100,
            label="Daftar Pustaka",
        )
    ]
    spans = [
        RawMatchSpan(
            span_id="sp-body",
            corpus_id="c-1",
            source_title="Sumber Uji",
            source_domain="ejournal.kampus.ac.id",
            source_category="PUBLICATION",
            source_url="https://ejournal.kampus.ac.id/1",
            match_layer="L0_EXACT",
            match_group="not_cited",
            doc_char_start=0,
            doc_char_end=150,
            doc_token_start=0,
            doc_token_end=25,
            word_count=25,
            similarity_ratio=1.0,
            matched_text="kata " * 25,
            source_excerpt="kata " * 25,
            is_quote=False,
            is_bibliography=False,
            is_short_ref=False,
        )
    ]
    cfg = FilterConfig(exclude_bibliography=True)

    m_v1 = compute_turnitin_metrics(100, spans, cfg, zones=zones, scoring_version=1)
    assert m_v1.similarity_index_pct == 25
    assert m_v1.eligible_words == 100

    m_v2 = compute_turnitin_metrics(100, spans, cfg, zones=zones, scoring_version=2)
    assert m_v2.eligible_words == 50
    assert m_v2.similarity_index_pct == 50


def test_zoning_recognizes_indonesian_narrative_citation_and_numbered_bib_heading() -> None:
    text = (
        "BAB I PENDAHULUAN\n"
        "Menurut Santoso (2024), perlindungan data pribadi menjadi prinsip utama hukum digital. "
        "Sebagaimana dikemukakan oleh Pratama & Wijaya (2023) dalam kajian regulasi publik.\n\n"
        "BAB VI DAFTAR PUSTAKA\n"
        "Santoso, B. (2024). Hukum Perlindungan Data Pribadi di Indonesia.\n"
    )
    tokens = tokenize_document(text)
    zones = detect_document_zones(text, tokens)
    ztypes = {z.zone_type for z in zones}
    assert "INLINE_CITATION" in ztypes
    assert "BIBLIOGRAPHY" in ztypes


def test_domain_agnostic_2pass_query_planner_covers_law_thesis_and_pass2_neighbors() -> None:
    from similarity_core.query_planner import (
        build_pass2_neighbor_queries,
        plan_adaptive_queries,
    )

    law_paras = [
        (
            f"Pasal {i} Undang-Undang Perlindungan Data Pribadi mengatur kewajiban pengendali "
            f"data elektronik dalam menjamin kerahasiaan subjek hukum pada sektor layanan publik "
            f"nasional secara akuntabel dan proporsional (Santoso, 2024). "
            + " ".join(f"yurisprudensi{i}ayat{k}" for k in range(30))
            + "."
        )
        for i in range(1, 140)
    ]
    law_doc = "BAB I PENDAHULUAN\n" + "\n\n".join(law_paras) + "\n\nDAFTAR PUSTAKA\nSantoso (2024)."
    tokens = tokenize_document(law_doc)
    zones = detect_document_zones(law_doc, tokens)
    plan = plan_adaptive_queries(law_doc, tokens, zones, max_web_queries=36)

    assert len(plan.web_queries) >= 24
    assert len(plan.web_queries) <= 45
    assert any("site:.ac.id" in q or "site:neliti.com" in q for q in plan.web_queries)
    assert plan.detected_language == "id"

    # Pass-2 neighbor probing around a matched token range [200, 240)
    pass2 = build_pass2_neighbor_queries(
        tokens, zones, matched_ranges=[(200, 240)], max_queries=6
    )
    assert len(pass2) >= 1
    assert all(len(q.split()) >= 5 for q in pass2)


def test_ai_providers_map_offsets_to_raw_text_use_originality_v5_and_route_id_to_gptzero() -> None:
    cover_and_tables = (
        "UNIVERSITAS NUSANTARA\nSKRIPSI SARJANA\n\n"
        + ("Tabel | Kolom A | Kolom B | Nilai 123\n" * 35)
        + "\n\n"
    )
    target_sentence = (
        "Oleh karena itu, penerapan sistem informasi akuntansi secara komprehensif "
        "memberikan fondasi utama bagi transparansi tata kelola keuangan organisasi modern."
    )
    prose_body = (
        f"{target_sentence} Selain itu, penguatan mekanisme pengawasan internal secara "
        "berkesinambungan memfasilitasi evaluasi kinerja operasional di seluruh divisi.\n\n"
    ) * 14
    raw_text = cover_and_tables + prose_body
    expected_offset = raw_text.index(target_sentence)
    assert expected_offset > 1000  # Prove large front-matter/table shift exists!

    seen_calls: list[tuple[str, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        import json as _json

        parsed = _json.loads(body) if body else {}
        seen_calls.append((str(request.url), parsed))
        if "api.gptzero.me" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "documents": [
                        {
                            "completely_generated_prob": 0.78,
                            "average_generated_prob": 0.78,
                            "sentences": [
                                {
                                    "sentence": target_sentence,
                                    "generated_prob": 0.91,
                                    "highlight_sentence_for_ai": True,
                                }
                            ],
                        }
                    ]
                },
            )
        if "api.originality.ai" in str(request.url):
            assert parsed.get("aiModelVersion") == "model-5.0"
            return httpx.Response(
                200,
                json={
                    "results": {
                        "ai": {
                            "score": {"fake": 0.82},
                            "blocks": [
                                {"text": target_sentence, "result": {"fake": 0.88}}
                            ],
                        }
                    }
                },
            )
        raise AssertionError(f"Unexpected AI provider hit for ID text: {request.url}")

    # 1. Auto mode on Indonesian text MUST skip Pangram & route to GPTZero first!
    cfg_auto = AiProviderConfig(
        provider="auto",
        pangram_api_key="pangram-key-should-not-be-called-for-id",
        gptzero_api_key="gptzero-test-key",
        originality_api_key="orig-test-key",
    )
    res, warns = asyncio.run(
        detect_ai_writing_async(
            raw_text,
            config=cfg_auto,
            enable_live=True,
            transport=httpx.MockTransport(handler),
            skip_ssrf_dns_for_test=True,
        )
    )
    assert warns == []
    assert res.provider == "gptzero"
    assert res.status == "DETECTED"
    assert len(res.highlighted_spans) >= 1
    sp = res.highlighted_spans[0]
    assert sp.char_start == expected_offset
    assert raw_text[sp.char_start : sp.char_end] == target_sentence

    # 2. Originality v3 adapter MUST send model-5.0 (not retired multilang) and map exact raw_text offset
    cfg_orig = AiProviderConfig(provider="originality", originality_api_key="orig-test-key")
    res_o, warns_o = asyncio.run(
        detect_ai_writing_async(
            raw_text,
            config=cfg_orig,
            enable_live=True,
            transport=httpx.MockTransport(handler),
            skip_ssrf_dns_for_test=True,
        )
    )
    assert warns_o == []
    assert res_o.provider == "originality"
    assert res_o.highlighted_spans[0].char_start == expected_offset


def test_tca_webhook_binds_rls_lookup_before_select_and_pdf_polls_until_complete() -> None:
    from verikarya_api.infrastructure.models import SimilarityReport
    from verikarya_api.services.tca_sync_service import (
        apply_tca_webhook_event,
        export_tca_official_pdf,
    )

    # 1. Verify RLS GUC is bound BEFORE SELECT SimilarityReport on PostgreSQL
    order: list[str] = []

    class _PgDialect:
        name = "postgresql"

    class _PgBind:
        dialect = _PgDialect()

    class _EmptyScalars:
        def first(self) -> None:
            return None

    class _EmptyRes:
        def scalars(self) -> _EmptyScalars:
            return _EmptyScalars()

    class _TracingPgSess:
        def get_bind(self) -> object:
            return _PgBind()

        async def execute(self, stmt: Any, params: Any = None) -> _EmptyRes:
            sql = str(stmt)
            if "app.webhook_lookup_ref" in sql:
                order.append("SET_RLS_LOOKUP")
            elif "FROM similarity_reports" in sql:
                order.append("SELECT_REPORT")
            return _EmptyRes()

    evt = TcaWebhookEvent(
        event_type="SIMILARITY_COMPLETE",
        submission_id="tca-sub-77",
        status="COMPLETE",
        delivery_id="del-77",
        raw={"overall_match_percentage": 22},
    )
    asyncio.run(apply_tca_webhook_event(_TracingPgSess(), evt))  # type: ignore[arg-type]
    assert order == ["SET_RLS_LOOKUP", "SELECT_REPORT"]

    # 2. Verify export_tca_official_pdf polls PROCESSING -> PROCESSING -> COMPLETE
    status_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal status_calls
        p = request.url.path
        if p.endswith("/similarity/pdf") and request.method == "POST":
            return httpx.Response(202, json={"pdf_id": "pdf-poll-1"})
        if p.endswith("/pdf/pdf-poll-1/status"):
            status_calls += 1
            if status_calls < 3:
                return httpx.Response(200, json={"status": "PROCESSING"})
            return httpx.Response(200, json={"status": "COMPLETE"})
        if p.endswith("/pdf/pdf-poll-1"):
            return httpx.Response(200, content=b"%PDF-1.7\n%%EOF\n")
        return httpx.Response(404)

    old_url, old_key = settings.tca_base_url, settings.tca_api_key
    settings.tca_base_url = "https://tenant.turnitin.com"
    settings.tca_api_key = "test-key"
    try:
        rep = SimilarityReport(
            id="rep-poll-1",
            submission_id="sub-poll-1",
            tenant_id="t-1",
            receipt_code="VK-POLL-1",
            tca_submission_id="tca-sub-poll",
        )
        pdf = asyncio.run(
            export_tca_official_pdf(
                rep,
                transport=httpx.MockTransport(handler),
                poll_interval_seconds=0.01,
                max_polls=5,
            )
        )
        assert pdf.startswith(b"%PDF-")
        assert status_calls == 3
    finally:
        settings.tca_base_url = old_url
        settings.tca_api_key = old_key


def test_corpus_clients_gates_s2_off_by_default_supports_exa_and_caches_queries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from verikarya_api.infrastructure import corpus_clients

    corpus_clients.clear_query_cache()

    async def _allow_host(
        url: str, allowed_hosts: frozenset[str] | None = None, **_kw: Any
    ) -> str:
        return url

    monkeypatch.setattr(corpus_clients, "validate_outbound_url_async", _allow_host)
    monkeypatch.setattr(settings, "allow_noncommercial_s2", False)
    monkeypatch.setattr(settings, "exa_api_key", "exa-test-key")
    monkeypatch.setattr(settings, "brave_search_api_key", "")
    monkeypatch.setattr(settings, "serper_api_key", "")
    monkeypatch.setattr(settings, "tavily_api_key", "")

    hosts_called: list[str] = []
    exa_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal exa_calls
        hosts_called.append(request.url.host)
        if request.url.host == "api.exa.ai":
            exa_calls += 1
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Kajian Hukum Perlindungan Data Pribadi",
                            "url": "https://jurnal.ugm.ac.id/hukum/article/view/101",
                            "text": (
                                "Perlindungan data pribadi merupakan hak konstitusional warga "
                                "negara dalam ekosistem digital yang wajib dijaga pengendali data."
                            ),
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "results": [],
                "data": [],
                "message": {"items": []},
                "response": {"results": {"result": []}},
                "query": {"search": [], "pages": {}},
            },
        )

    transport = httpx.MockTransport(handler)
    cands1, _ = asyncio.run(
        corpus_clients.fetch_live_tricorpus_candidates(
            ["perlindungan data pribadi hak konstitusional warga negara"],
            [],
            enable_live=True,
            enable_oa_hydration=False,
            transport=transport,
        )
    )
    assert "api.semanticscholar.org" not in hosts_called
    assert "www.googleapis.com" not in hosts_called
    assert exa_calls >= 1
    assert any(c.corpus_id.startswith("web-exa-") for c in cands1)

    # Second identical call MUST hit L1 24h query cache (zero extra Exa API hits!)
    prev_exa = exa_calls
    cands2, _ = asyncio.run(
        corpus_clients.fetch_live_tricorpus_candidates(
            ["perlindungan data pribadi hak konstitusional warga negara"],
            [],
            enable_live=True,
            enable_oa_hydration=False,
            transport=transport,
        )
    )
    assert exa_calls == prev_exa
    assert any(c.corpus_id.startswith("web-exa-") for c in cands2)


def test_scan_service_passes_winnowing_query_hashes_to_corpus_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from verikarya_api.core.security import AuthenticatedUser
    from verikarya_api.infrastructure.database import create_engine_for_url, init_db_schema
    from verikarya_api.infrastructure.storage import SubmissionFileStore
    from verikarya_api.services import scan_service
    from verikarya_api.services.seed_service import (
        DEMO_INSTRUCTOR_ID,
        DEMO_TENANT_ID,
        seed_initial_workspace,
    )

    seen_hashes: list[set[int] | None] = []
    orig_get = scan_service.get_candidates_for_tenant

    async def _spy_get_candidates(
        session: Any,
        tenant_id: str,
        exclude_submission_id: str | None = None,
        *,
        query_hashes: set[int] | None = None,
        max_candidates: int = 250,
    ) -> Any:
        seen_hashes.append(query_hashes)
        return await orig_get(
            session,
            tenant_id,
            exclude_submission_id,
            query_hashes=query_hashes,
            max_candidates=max_candidates,
        )

    monkeypatch.setattr(scan_service, "get_candidates_for_tenant", _spy_get_candidates)

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'qhash.db').as_posix()}"

    async def _run() -> None:
        eng = create_engine_for_url(db_url)
        try:
            await init_db_schema(eng)
            maker = async_sessionmaker(bind=eng, expire_on_commit=False, class_=AsyncSession)
            store = SubmissionFileStore(tmp_path / "store")
            async with maker() as sess:
                await seed_initial_workspace(sess, store)
            user = AuthenticatedUser(
                user_id=DEMO_INSTRUCTOR_ID,
                tenant_id=DEMO_TENANT_ID,
                email="dosen@univ-nusantara.ac.id",
                full_name="Dr. Hendra",
                role="instructor",
            )
            async with maker() as sess:
                await scan_service.execute_full_scan(
                    sess,
                    store,
                    user,
                    title="Uji Pre-Filter Winnowing",
                    author_name="Tester",
                    faculty="Fasilkom",
                    original_filename="uji.txt",
                    mime_type="text/plain",
                    raw_bytes=b"Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten mendeteksi salinan leksikal.",
                    extracted_text="Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten mendeteksi salinan leksikal.",
                    page_count=1,
                    deposit_policy="NO_REPOSITORY",
                    enable_live_external=False,
                )
        finally:
            await eng.dispose()

    asyncio.run(_run())
    assert len(seen_hashes) >= 1
    assert seen_hashes[-1] is not None and len(seen_hashes[-1]) > 0
