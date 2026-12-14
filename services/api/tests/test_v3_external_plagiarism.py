"""TDD tests for Phase 4: External Plagiarism Pro Connectors (Copyleaks v3, DrillBit v1) & Webhooks."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient


def test_copyleaks_v3_adapter_submits_with_no_repository_and_normalizes_webhook() -> None:
    from external_plagiarism import CopyleaksV3Adapter

    captured_submit: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if "id.copyleaks.com/v3/account/login/api" in u:
            return httpx.Response(200, json={"access_token": "cp-jwt-test"})
        if "api.copyleaks.com/v3/scans/submit/file/" in u:
            captured_submit["headers"] = dict(request.headers)
            captured_submit["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(201, json={"status": "submitted"})
        return httpx.Response(404)

    async def _run() -> None:
        adapter = CopyleaksV3Adapter(
            email="integrity@univ-nusantara.ac.id",
            api_key="cp-api-key-1234",
            sandbox=True,
            transport=httpx.MockTransport(handler),
            skip_ssrf_dns_for_test=True,
        )
        handle = await adapter.submit_document(
            scan_id="scan-cp-001",
            filename="skripsi.pdf",
            content_bytes=b"%PDF-1.7\nSample",
            webhook_url="https://api.verikarya.local/v1/webhooks/copyleaks/univ-nusantara/{STATUS}/scan-cp-001",
            webhook_token="wh-test-fixture-999",  # noqa: S106
            deposit_policy="NO_REPOSITORY",
        )
        assert handle.provider_code == "copyleaks"
        assert handle.external_scan_id == "scan-cp-001"
        body = captured_submit["body"]
        assert isinstance(body, dict)
        props = body["properties"]
        assert isinstance(props, dict)
        assert props["sandbox"] is True
        assert props["indexing"]["exclude"] is True  # UU PDP NO_REPOSITORY!
        assert props["webhooks"]["headers"] == [
            ["X-VeriKarya-Webhook-Token", "wh-test-fixture-999"]
        ]

        normalized = adapter.normalize_webhook_payload(
            {
                "scannedDocument": {"scanId": "scan-cp-001", "totalWords": 500},
                "results": {
                    "score": {"aggregatedScore": 24.6, "identicalWords": 123},
                    "internet": [
                        {
                            "id": "src-1",
                            "url": "https://jurnal.kampus.ac.id/artikel/12",
                            "title": "Artikel Jurnal Nasional",
                            "matchedWords": 80,
                            "introduction": "Implementasi basis data relasional terdistribusi.",
                        }
                    ],
                },
            }
        )
        assert normalized.overall_similarity_pct == 25
        assert normalized.matched_words == 123
        assert len(normalized.sources) == 1
        assert normalized.sources[0].domain == "jurnal.kampus.ac.id"

    asyncio.run(_run())


def test_drillbit_v1_adapter_submits_and_normalizes_webhook() -> None:
    from external_plagiarism import DrillBitV1Adapter

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if "/api/v1/auth/token" in u:
            return httpx.Response(200, json={"token": "db-jwt-xyz"})
        if "/api/v1/submissions" in u:
            return httpx.Response(200, json={"paper_id": "DB-998877", "status": "queued"})
        return httpx.Response(404)

    async def _run() -> None:
        adapter = DrillBitV1Adapter(
            api_key="db-key-5555",
            email="admin@univ-nusantara.ac.id",
            base_url="https://api.drillbitplagiarism.com",
            transport=httpx.MockTransport(handler),
            skip_ssrf_dns_for_test=True,
        )
        handle = await adapter.submit_document(
            scan_id="scan-db-001",
            filename="tesis.pdf",
            content_bytes=b"%PDF-1.7\nTesis",
            webhook_url="https://api.verikarya.local/v1/webhooks/drillbit/univ-nusantara",
            webhook_token="db-wh-test-fixture",  # noqa: S106
            deposit_policy="NO_REPOSITORY",
        )
        assert handle.provider_code == "drillbit"
        assert handle.external_scan_id == "DB-998877"

        normalized = adapter.normalize_webhook_payload(
            {
                "paper_id": "DB-998877",
                "similarity_percent": 18.4,
                "matched_words": 92,
                "sources": [
                    {
                        "id": "db-src-1",
                        "title": "Prosiding Informatika Indonesia",
                        "url": "https://prosiding.kampus.ac.id/paper/5",
                        "matched_words": 92,
                        "category": "PUBLICATION",
                    }
                ],
            }
        )
        assert normalized.overall_similarity_pct == 18
        assert len(normalized.sources) == 1
        assert normalized.sources[0].source_category == "PUBLICATION"

    asyncio.run(_run())


def test_pro_webhooks_enforce_constant_time_token_and_update_scan_job(
    tmp_path: Path,
) -> None:
    from verikarya_api.main import create_app

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'pro_wh.db').as_posix()}"
    app = create_app(database_url=db_url, storage_dir=tmp_path / "uploads")

    with TestClient(app) as client:
        tok_inst = client.post("/v1/auth/demo-session?role=instructor").json()["access_token"]
        h_inst = {"Authorization": f"Bearer {tok_inst}"}

        # Store encrypted Copyleaks & DrillBit webhook secrets for univ-nusantara
        r_cp = client.post(
            "/v1/admin/providers/copyleaks",
            headers=h_inst,
            json={
                "enabled": True,
                "api_key": "cp_test_key_1111",
                "email": "integrity@univ-nusantara.ac.id",
                "webhook_secret": "super-secret-cp-token-42",
                "sandbox": True,
            },
        )
        assert r_cp.status_code == 200

        r_db = client.post(
            "/v1/admin/providers/drillbit",
            headers=h_inst,
            json={
                "enabled": True,
                "api_key": "db_test_key_2222",
                "email": "integrity@univ-nusantara.ac.id",
                "webhook_secret": "super-secret-db-token-99",
            },
        )
        assert r_db.status_code == 200

        # Invalid token MUST fail closed with 401
        bad_cp = client.post(
            "/v1/webhooks/copyleaks/univ-nusantara/completed/scan-001",
            headers={"X-VeriKarya-Webhook-Token": "wrong-token"},
            json={"results": {"score": {"aggregatedScore": 12}}},
        )
        assert bad_cp.status_code == 401

        # Valid Copyleaks webhook returns 202 accepted with normalized score
        ok_cp = client.post(
            "/v1/webhooks/copyleaks/univ-nusantara/completed/scan-001",
            headers={"X-VeriKarya-Webhook-Token": "super-secret-cp-token-42"},
            json={
                "scannedDocument": {"scanId": "scan-001", "totalWords": 400},
                "results": {"score": {"aggregatedScore": 15.2, "identicalWords": 61}},
            },
        )
        assert ok_cp.status_code == 202
        assert ok_cp.json()["provider"] == "copyleaks"
        assert ok_cp.json()["similarity_pct"] == 15

        # Invalid DrillBit PUT webhook fails closed 401
        bad_db = client.put(
            "/v1/webhooks/drillbit/univ-nusantara",
            headers={"X-VeriKarya-Webhook-Token": "wrong"},
            json={"paper_id": "DB-1", "similarity_percent": 11},
        )
        assert bad_db.status_code == 401

        # Valid DrillBit PUT webhook returns 202 accepted
        ok_db = client.put(
            "/v1/webhooks/drillbit/univ-nusantara",
            headers={"X-VeriKarya-Webhook-Token": "super-secret-db-token-99"},
            json={"paper_id": "DB-1", "similarity_percent": 11.4, "matched_words": 45},
        )
        assert ok_db.status_code == 202
        assert ok_db.json()["provider"] == "drillbit"
        assert ok_db.json()["similarity_pct"] == 11
