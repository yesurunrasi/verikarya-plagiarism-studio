"""Pure async httpx Copyleaks API v3 adapter (no third-party SDK, UU PDP safe)."""

from __future__ import annotations

import base64
import ipaddress
import re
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

COPYLEAKS_ID_HOST = "id.copyleaks.com"
COPYLEAKS_API_HOST = "api.copyleaks.com"
COPYLEAKS_ALLOWED_HOSTS = frozenset({COPYLEAKS_ID_HOST, COPYLEAKS_API_HOST})
_SAFE_SCAN_ID_RE = re.compile(r"^[A-Za-z0-9\-_]{3,64}$")


def _validate_copyleaks_url(url: str, *, skip_dns: bool = False) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in COPYLEAKS_ALLOWED_HOSTS:
        raise ValueError(f"Blocked non-Copyleaks outbound host: {host}")
    if skip_dns:
        return url
    for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP):
        ip_obj = ipaddress.ip_address(info[4][0])
        if not ip_obj.is_global or ip_obj.is_private or ip_obj.is_loopback:
            raise ValueError(f"Blocked non-global IP for Copyleaks: {ip_obj}")
    return url


def _safe_domain(url: str | None, fallback: str = "web.source") -> str:
    if not url:
        return fallback
    host = (urlparse(url).hostname or "").strip().lower()
    return host or fallback


class CopyleaksV3Adapter:
    """Async Copyleaks v3 submitter & webhook normalizer with NO_REPOSITORY guard."""

    def __init__(
        self,
        *,
        email: str,
        api_key: str,
        sandbox: bool = False,
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
        skip_ssrf_dns_for_test: bool = False,
    ) -> None:
        self.email = email.strip()
        self.api_key = api_key.strip()
        self.sandbox = sandbox
        self.timeout_seconds = max(2.0, timeout_seconds)
        self._transport = transport
        self._skip_dns = skip_ssrf_dns_for_test

    async def authenticate(self, client: httpx.AsyncClient) -> str:
        """Exchange email + API key for a short-lived Copyleaks v3 Bearer JWT."""
        url = f"https://{COPYLEAKS_ID_HOST}/v3/account/login/api"
        _validate_copyleaks_url(url, skip_dns=self._skip_dns)
        resp = await client.post(
            url,
            json={"email": self.email, "key": self.api_key},
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"Autentikasi Copyleaks v3 gagal (HTTP {resp.status_code})."
            )
        token = str(resp.json().get("access_token") or "").strip()
        if not token:
            raise RuntimeError("Copyleaks v3 tidak mengembalikan access_token.")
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
        """Submit document to Copyleaks v3 enforcing NO_REPOSITORY guard."""
        cleaned_id = scan_id.strip()
        if not _SAFE_SCAN_ID_RE.match(cleaned_id):
            raise ValueError("scan_id Copyleaks tidak valid.")
        submit_url = (
            f"https://{COPYLEAKS_API_HOST}/v3/scans/submit/file/{cleaned_id}"
        )
        _validate_copyleaks_url(submit_url, skip_dns=self._skip_dns)

        no_repo = deposit_policy.upper() == "NO_REPOSITORY"
        payload: dict[str, Any] = {
            "base64": base64.b64encode(content_bytes).decode("ascii"),
            "filename": filename[:180],
            "properties": {
                "sandbox": self.sandbox,
                "indexing": {"exclude": no_repo},
                "webhooks": {
                    "status": webhook_url,
                    "headers": [["X-VeriKarya-Webhook-Token", webhook_token]],
                },
            },
        }
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            token = await self.authenticate(client)
            resp = await client.put(
                submit_url,
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            if resp.status_code not in (200, 201, 202):
                raise RuntimeError(
                    f"Submit Copyleaks v3 ditolak (HTTP {resp.status_code})."
                )
        return ExternalSubmissionHandle(
            provider_code="copyleaks",
            external_scan_id=cleaned_id,
            status="SUBMITTED",
        )

    def normalize_webhook_payload(
        self, payload: dict[str, Any]
    ) -> ExternalNormalizedResult:
        """Normalize Copyleaks v3 completed webhook JSON into domain DTO."""
        scanned = payload.get("scannedDocument")
        scanned_dict = scanned if isinstance(scanned, dict) else {}
        scan_id = str(scanned_dict.get("scanId") or "")
        total_words = int(scanned_dict.get("totalWords") or 0)

        results = payload.get("results")
        res_dict = results if isinstance(results, dict) else {}
        raw_score_obj = res_dict.get("score")
        score_dict: dict[str, Any] = (
            raw_score_obj if isinstance(raw_score_obj, dict) else {}
        )
        raw_score = float(score_dict.get("aggregatedScore") or 0.0)
        overall_pct = max(0, min(100, int(round(raw_score))))
        matched_words = int(
            score_dict.get("identicalWords")
            or score_dict.get("matchedWords")
            or 0
        )

        sources: list[ExternalSourceHit] = []
        cat_map: tuple[tuple[str, SourceCategory], ...] = (
            ("internet", "INTERNET"),
            ("database", "PUBLICATION"),
            ("batch", "STUDENT_PAPER"),
            ("repositories", "STUDENT_PAPER"),
        )
        for key, cat in cat_map:
            items = res_dict.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                url = (
                    str(item.get("url")).strip()
                    if isinstance(item.get("url"), str) and item.get("url")
                    else None
                )
                title = str(item.get("title") or url or "Copyleaks Source")[:255]
                sources.append(
                    ExternalSourceHit(
                        external_source_id=str(item.get("id") or title[:32]),
                        title=title,
                        domain=_safe_domain(url, "copyleaks.source"),
                        source_category=cat,
                        source_url=url,
                        matched_words=int(item.get("matchedWords") or 0),
                        excerpt=str(item.get("introduction") or "")[:400],
                    )
                )

        return ExternalNormalizedResult(
            provider_code="copyleaks",
            external_scan_id=scan_id,
            overall_similarity_pct=overall_pct,
            matched_words=matched_words,
            total_words=total_words,
            sources=tuple(sources),
        )
