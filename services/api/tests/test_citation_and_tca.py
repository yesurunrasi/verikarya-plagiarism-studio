"""Unit tests for citation_auditor v2 (multi-agency DOI, retraction, FR-18) & tca_adapter."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from citation_auditor import (
    ExtractedCitation,
    audit_citation_consistency,
    extract_citations_from_text,
    verify_citations,
)
from tca_adapter import (
    TcaEulaRequiredError,
    TcaV1Client,
    parse_tca_webhook_event,
)


def test_datacite_arxiv_doi_falls_back_to_openalex_when_crossref_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.crossref.org":
            return httpx.Response(404, json={"status": "failed"})
        if request.url.host == "api.openalex.org":
            return httpx.Response(
                200,
                json={
                    "display_name": "Attention Is All You Need",
                    "publication_year": 2017,
                    "is_retracted": False,
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    cite = ExtractedCitation(
        raw_reference=(
            "Vaswani, A. (2017). Attention Is All You Need. "
            "DOI: 10.48550/arXiv.1706.03762"
        ),
        doi="10.48550/arXiv.1706.03762",
        claimed_year=2017,
    )
    res = asyncio.run(
        verify_citations([cite], enable_live_http=True, transport=transport)
    )
    assert len(res) == 1
    assert res[0].status == "verified"
    assert "OpenAlex" in res[0].evidence


def test_hijacked_doi_with_unrelated_title_and_retracted_paper_flagged() -> None:
    from urllib.parse import unquote

    def handler(request: httpx.Request) -> httpx.Response:
        decoded_url = unquote(str(request.url))
        if "10.1000/hijack" in decoded_url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Marine Coral Bleaching Patterns in Pacific Reefs"],
                        "issued": {"date-parts": [[2024]]},
                    }
                },
            )
        if "10.1000/retracted" in decoded_url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Deep Neural Plagiarism Study"],
                        "issued": {"date-parts": [[2023]]},
                        "update-to": [{"type": "retraction", "label": "Retraction"}],
                    }
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    cites = [
        ExtractedCitation(
            raw_reference=(
                "Budi, A. (2024). Quantum Blockchain Accounting for Campus Finance. "
                "DOI: 10.1000/hijack"
            ),
            doi="10.1000/hijack",
            claimed_year=2024,
        ),
        ExtractedCitation(
            raw_reference=(
                "Sari, D. (2023). Deep Neural Plagiarism Study. "
                "DOI: 10.1000/retracted"
            ),
            doi="10.1000/retracted",
            claimed_year=2023,
        ),
    ]
    res = asyncio.run(
        verify_citations(cites, enable_live_http=True, transport=transport)
    )
    assert res[0].status == "mismatch"
    assert "Judul" in res[0].status_label
    assert res[1].status == "mismatch"
    assert "Ditarik" in res[1].status_label


def test_bidirectional_citation_consistency_detects_missing_and_uncited() -> None:
    sample = (
        "Bab I Pendahuluan\n"
        "Analisis integritas akademik penting (Santoso & Wibowo, 2024). "
        "Regulasi nasional juga mengatur plagiarisme (Kemenristek, 2023).\n\n"
        "Daftar Pustaka\n"
        "Santoso, B., & Wibowo, A. (2024). Pedoman Integritas Akademik Nasional.\n"
        "Kurniawan, D., & Pratama, F. (2026). Zero-Shot Semantic Plagiarism Graph.\n"
    )
    cites = extract_citations_from_text(sample)
    report = audit_citation_consistency(sample, cites)
    assert report.in_text_citations_found >= 2
    assert report.bibliography_entries_found == 2
    assert any("Kemenristek" in item for item in report.missing_in_bibliography)
    assert any("Kurniawan" in item for item in report.uncited_in_body)


def test_tca_v1_client_workflow_and_451_eula_handling() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-tca-key"
        assert request.headers["X-Turnitin-Integration-Name"] == "VeriKarya"
        path = request.url.path
        if path.endswith("/features-enabled"):
            return httpx.Response(200, json={"tenant": {"require_eula": True}})
        if path.endswith("/submissions") and request.method == "POST":
            return httpx.Response(451, json={"message": "EULA required"})
        if path.endswith("/eula/v1beta/accept"):
            return httpx.Response(200, json={"accepted": True})
        if path.endswith("/submissions/sub-1/similarity") and request.method == "GET":
            return httpx.Response(
                200,
                json={"status": "COMPLETE", "overall_match_percentage": 18},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    client = TcaV1Client(
        base_url="https://example.turnitin.com",
        api_key="test-tca-key",
        transport=transport,
    )

    async def _run() -> None:
        features = await client.get_features_enabled()
        assert features["tenant"]["require_eula"] is True
        with pytest.raises(TcaEulaRequiredError):
            await client.create_submission(
                owner="u1", submitter="u1", title="Skripsi Uji"
            )
        accepted = await client.accept_eula("v1beta", "u1", "2026-12-09T00:00:00Z")
        assert accepted["accepted"] is True
        sim = await client.get_similarity("sub-1")
        assert sim["overall_match_percentage"] == 18

    asyncio.run(_run())

    evt = parse_tca_webhook_event(
        json.dumps({"event": "SIMILARITY_COMPLETE", "submission_id": "sub-1"}).encode()
    )
    assert evt.event_type == "SIMILARITY_COMPLETE"
    assert evt.submission_id == "sub-1"


def test_live_citation_verifier_never_trusts_offline_fixture_registry() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    cite = ExtractedCitation(
        raw_reference=(
            "Santoso, B. (2024). Pedoman Integritas Akademik. "
            "DOI: 10.1000/verikarya.2024.001"
        ),
        doi="10.1000/verikarya.2024.001",
        claimed_year=2024,
    )
    res = asyncio.run(
        verify_citations([cite], enable_live_http=True, transport=transport)
    )
    assert len(res) == 1
    assert res[0].status == "not_found"


def test_tca_v1_client_ssrf_guard_and_pdf_export_endpoints() -> None:
    with pytest.raises(ValueError):
        TcaV1Client(base_url="http://127.0.0.1:8080", api_key="k")
    with pytest.raises(ValueError):
        TcaV1Client(base_url="https://169.254.169.254", api_key="k")

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/webhooks") and request.method == "POST":
            return httpx.Response(201, json={"id": "wh-1"})
        if path.endswith("/submissions/sub-9/similarity/pdf") and request.method == "POST":
            return httpx.Response(202, json={"pdf_id": "pdf-99", "status": "PROCESSING"})
        if path.endswith("/submissions/sub-9/similarity/pdf/pdf-99/status"):
            return httpx.Response(200, json={"pdf_id": "pdf-99", "status": "COMPLETE"})
        if path.endswith("/submissions/sub-9/similarity/pdf/pdf-99"):
            return httpx.Response(200, content=b"%PDF-1.4\n%%EOF\n")
        return httpx.Response(404)

    async def _run() -> None:
        async with TcaV1Client(
            base_url="https://tenant.turnitin.com",
            api_key="live-key",
            transport=httpx.MockTransport(handler),
        ) as client:
            import secrets

            wh = await client.register_webhook(
                url="https://api.verikarya.org/v1/webhooks/tca",
                signing_secret=secrets.token_hex(16),
                event_types=["SIMILARITY_COMPLETE"],
            )
            assert wh["id"] == "wh-1"
            req = await client.request_similarity_pdf("sub-9")
            assert req["pdf_id"] == "pdf-99"
            st = await client.get_similarity_pdf_status("sub-9", "pdf-99")
            assert st["status"] == "COMPLETE"
            pdf_bytes = await client.download_similarity_pdf("sub-9", "pdf-99")
            assert pdf_bytes.startswith(b"%PDF-")

    asyncio.run(_run())
