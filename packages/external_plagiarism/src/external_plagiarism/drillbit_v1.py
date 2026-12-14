"""Pure async httpx DrillBit API v1 adapter (Pro institutional connector)."""

from __future__ import annotations

import base64
import ipaddress
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from similarity_core.models import SourceCategory

from .port import (
    ExternalNormalizedResult,
    ExternalSourceHit,
    ExternalSubmissionHandle,
)

DEFAULT_DRILLBIT_BASE = "https://api.drillbitplagiarism.com"


def _validate_https_public(url: str, *, skip_dns: bool = False) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        raise ValueError("DrillBit endpoint wajib menggunakan HTTPS valid.")
    if host in ("localhost", "127.0.0.1", "::1", "169.254.169.254"):
        raise ValueError("Host DrillBit diblokir pemeriksaan SSRF.")
    if skip_dns:
        return url
    for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP):
        ip_obj = ipaddress.ip_address(info[4][0])
        if not ip_obj.is_global or ip_obj.is_private or ip_obj.is_loopback:
            raise ValueError(f"IP non-publik DrillBit diblokir: {ip_obj}")
    return url


def _map_category(raw: str) -> SourceCategory:
    low = raw.strip().upper()
    if low in ("PUBLICATION", "JOURNAL", "CROSSREF"):
        return "PUBLICATION"
    if low in ("STUDENT_PAPER", "REPOSITORY", "INSTITUTION"):
        return "STUDENT_PAPER"
    return "INTERNET"


class DrillBitV1Adapter:
    """Async DrillBit v1 submitter & PUT webhook normalizer."""

    def __init__(
        self,
        *,
        api_key: str,
        email: str = "",
        base_url: str = DEFAULT_DRILLBIT_BASE,
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
        skip_ssrf_dns_for_test: bool = False,
    ) -> None:
        self.api_key = api_key.strip()
        self.email = email.strip()
        self.base_url = (base_url or DEFAULT_DRILLBIT_BASE).rstrip("/")
        self.timeout_seconds = max(2.0, timeout_seconds)
        self._transport = transport
        self._skip_dns = skip_ssrf_dns_for_test

    async def authenticate(self, client: httpx.AsyncClient) -> str:
        """Obtain DrillBit v1 session token via HTTPS API."""
        url = f"{self.base_url}/api/v1/auth/token"
        _validate_https_public(url, skip_dns=self._skip_dns)
        resp = await client.post(
            url,
            json={"email": self.email, "api_key": self.api_key},
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"Autentikasi DrillBit v1 gagal (HTTP {resp.status_code})."
            )
        token = str(
            resp.json().get("token") or resp.json().get("access_token") or ""
        ).strip()
        if not token:
            raise RuntimeError("DrillBit v1 tidak mengembalikan token akses.")
        return token

    async def submit_document(
        self,
        *,
        scan_id: str,
        filename: str,
        content_bytes: bytes,
        webhook_url: str,
        webhook_token: str,
        deposit_policy: str = "NO_REPOSITORY",
    ) -> ExternalSubmissionHandle:
        """Submit document to DrillBit v1 respecting NO_REPOSITORY exclusion."""
        submit_url = f"{self.base_url}/api/v1/submissions"
        _validate_https_public(submit_url, skip_dns=self._skip_dns)
        no_repo = deposit_policy.upper() == "NO_REPOSITORY"
        body: dict[str, Any] = {
            "client_scan_id": scan_id,
            "filename": filename[:180],
            "file_base64": base64.b64encode(content_bytes).decode("ascii"),
            "exclude_from_repository": no_repo,
            "webhook_url": webhook_url,
            "webhook_headers": {"X-VeriKarya-Webhook-Token": webhook_token},
        }
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            token = await self.authenticate(client)
            resp = await client.post(
                submit_url,
                headers={"Authorization": f"Bearer {token}"},
                json=body,
            )
            if resp.status_code not in (200, 201, 202):
                raise RuntimeError(
                    f"Submit DrillBit v1 ditolak (HTTP {resp.status_code})."
                )
            data = resp.json()
            paper_id = str(data.get("paper_id") or data.get("id") or scan_id)
        return ExternalSubmissionHandle(
            provider_code="drillbit",
            external_scan_id=paper_id,
            status="SUBMITTED",
        )

    def normalize_webhook_payload(
        self, payload: dict[str, Any]
    ) -> ExternalNormalizedResult:
        """Normalize DrillBit PUT callback payload into domain DTO."""
        paper_id = str(payload.get("paper_id") or payload.get("id") or "")
        sim_raw = float(
            payload.get("similarity_percent")
            or payload.get("similarity_score")
            or 0.0
        )
        overall_pct = max(0, min(100, int(round(sim_raw))))
        matched_words = int(payload.get("matched_words") or 0)
        total_words = int(payload.get("total_words") or 0)

        pdf_url = payload.get("report_pdf_url")
        safe_pdf_url = (
            str(pdf_url).strip()
            if isinstance(pdf_url, str) and pdf_url.startswith("https://")
            else None
        )

        sources: list[ExternalSourceHit] = []
        raw_sources = payload.get("sources")
        if isinstance(raw_sources, list):
            for item in raw_sources:
                if not isinstance(item, dict):
                    continue
                url = (
                    str(item.get("url")).strip()
                    if isinstance(item.get("url"), str) and item.get("url")
                    else None
                )
                host = (urlparse(url).hostname or "").lower() if url else ""
                title = str(item.get("title") or url or "DrillBit Source")[:255]
                sources.append(
                    ExternalSourceHit(
                        external_source_id=str(item.get("id") or title[:32]),
                        title=title,
                        domain=host or "drillbit.source",
                        source_category=_map_category(
                            str(item.get("category") or "INTERNET")
                        ),
                        source_url=url,
                        matched_words=int(item.get("matched_words") or 0),
                        excerpt=str(item.get("excerpt") or "")[:400],
                    )
                )

        return ExternalNormalizedResult(
            provider_code="drillbit",
            external_scan_id=paper_id,
            overall_similarity_pct=overall_pct,
            matched_words=matched_words,
            total_words=total_words,
            sources=tuple(sources),
            report_pdf_url=safe_pdf_url,
        )
