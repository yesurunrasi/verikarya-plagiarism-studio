"""Clean-room Official Turnitin Core API (TCA v1) async HTTP client."""

from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx

_BLOCKED_TCA_HOSTS = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",  # noqa: S104
        "169.254.169.254",
        "metadata.google.internal",
    }
)


class TcaApiError(RuntimeError):
    """Raised when a TCA v1 endpoint returns a non-2xx HTTP status."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(f"TCA v1 HTTP {status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class TcaEulaRequiredError(TcaApiError):
    """Raised on HTTP 451 when the tenant/user has not accepted Turnitin EULA."""

    def __init__(self, detail: str = "EULA acceptance required") -> None:
        super().__init__(status_code=451, detail=detail)


def _validate_tca_base_url(base_url: str) -> str:
    parsed = urlparse(base_url.strip())
    host = (parsed.hostname or "").strip().lower()
    if (
        parsed.scheme != "https"
        or not host
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError("TCA v1 base_url harus menggunakan HTTPS port 443 yang valid.")
    if host in _BLOCKED_TCA_HOSTS:
        raise ValueError("Host TCA v1 diblokir oleh kebijakan keamanan SSRF.")
    try:
        ip_obj = ipaddress.ip_address(host)
        if not ip_obj.is_global or ip_obj.is_private or ip_obj.is_loopback:
            raise ValueError("IP privat/lokal tidak diizinkan untuk TCA v1 base_url.")
    except ValueError as exc:
        if "tidak diizinkan" in str(exc):
            raise
    cleaned = base_url.strip().rstrip("/")
    return cleaned if cleaned.endswith("/api/v1") else f"{cleaned}/api/v1"


class TcaV1Client:
    """Async client implementing the official Turnitin Core API (TCA v1) lifecycle."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        integration_name: str = "VeriKarya",
        integration_version: str = "2.1.0",
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_root = _validate_tca_base_url(base_url)
        if not api_key.strip():
            raise ValueError("TCA v1 api_key tidak boleh kosong.")
        self._timeout = timeout_seconds
        self._transport = transport
        self._shared_client: httpx.AsyncClient | None = None
        self._headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "X-Turnitin-Integration-Name": integration_name,
            "X-Turnitin-Integration-Version": integration_version,
            "Accept": "application/json",
        }

    async def __aenter__(self) -> TcaV1Client:
        if self._shared_client is None:
            self._shared_client = httpx.AsyncClient(
                timeout=self._timeout,
                headers=self._headers,
                follow_redirects=False,
                transport=self._transport,
            )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._shared_client is not None:
            await self._shared_client.aclose()
            self._shared_client = None

    async def _send(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        content: bytes | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        headers = dict(self._headers)
        if extra_headers:
            headers.update(extra_headers)
        url = f"{self._api_root}{path}"

        if self._shared_client is not None:
            resp = await self._shared_client.request(
                method, url, json=json_body, content=content, headers=headers
            )
        else:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                headers=headers,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                resp = await client.request(
                    method, url, json=json_body, content=content
                )

        if resp.status_code == 451:
            raise TcaEulaRequiredError(resp.text[:240] or "EULA required")
        if resp.status_code >= 400:
            raise TcaApiError(resp.status_code, resp.text[:240])
        return resp

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        content: bytes | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        resp = await self._send(
            method,
            path,
            json_body=json_body,
            content=content,
            extra_headers=extra_headers,
        )
        if not resp.content:
            return {}
        data = resp.json()
        return data if isinstance(data, dict) else {"data": data}

    async def get_features_enabled(self) -> dict[str, Any]:
        """GET /api/v1/features-enabled."""
        return await self._request_json("GET", "/features-enabled")

    async def accept_eula(
        self,
        version: str,
        user_id: str,
        accepted_timestamp: str,
        language: str = "en-US",
    ) -> dict[str, Any]:
        """POST /api/v1/eula/{version}/accept."""
        safe_ver = quote(version.strip(), safe="")
        payload = {
            "user_id": user_id,
            "accepted_timestamp": accepted_timestamp,
            "language": language,
        }
        return await self._request_json(
            "POST", f"/eula/{safe_ver}/accept", json_body=payload
        )

    async def register_webhook(
        self,
        *,
        url: str,
        signing_secret: str,
        event_types: list[str] | None = None,
        description: str = "VeriKarya Integrity Webhook",
    ) -> dict[str, Any]:
        """POST /api/v1/webhooks."""
        payload = {
            "url": url,
            "signing_secret": signing_secret,
            "event_types": event_types
            or ["SUBMISSION_COMPLETE", "SIMILARITY_COMPLETE", "PDF_STATUS"],
            "description": description,
        }
        return await self._request_json("POST", "/webhooks", json_body=payload)

    async def create_submission(
        self,
        *,
        owner: str,
        submitter: str,
        title: str,
        submitter_default_permission_set: str = "USER",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """POST /api/v1/submissions."""
        payload: dict[str, Any] = {
            "owner": owner,
            "submitter": submitter,
            "title": title,
            "submitter_default_permission_set": submitter_default_permission_set,
        }
        if metadata:
            payload["metadata"] = metadata
        return await self._request_json("POST", "/submissions", json_body=payload)

    async def get_submission(self, submission_id: str) -> dict[str, Any]:
        """GET /api/v1/submissions/{id}."""
        safe_id = quote(submission_id.strip(), safe="")
        return await self._request_json("GET", f"/submissions/{safe_id}")

    async def upload_original(
        self, submission_id: str, filename: str, content: bytes
    ) -> None:
        """PUT /api/v1/submissions/{id}/original (binary/octet-stream)."""
        safe_id = quote(submission_id.strip(), safe="")
        safe_name = re.sub(r"[^A-Za-z0-9._\-]", "_", filename) or "document.pdf"
        await self._request_json(
            "PUT",
            f"/submissions/{safe_id}/original",
            content=content,
            extra_headers={
                "Content-Type": "binary/octet-stream",
                "Content-Disposition": f'inline; filename="{safe_name}"',
            },
        )

    async def request_similarity(
        self,
        submission_id: str,
        *,
        indexing_settings: dict[str, Any] | None = None,
        generation_settings: dict[str, Any] | None = None,
        view_settings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """PUT /api/v1/submissions/{id}/similarity."""
        safe_id = quote(submission_id.strip(), safe="")
        payload: dict[str, Any] = {
            "indexing_settings": indexing_settings or {"add_to_index": False},
            "generation_settings": generation_settings
            or {
                "search_repositories": [
                    "INTERNET",
                    "PUBLICATION",
                    "CROSSREF",
                    "SUBMITTED_WORK",
                ]
            },
            "view_settings": view_settings
            or {
                "exclude_quotes": False,
                "exclude_bibliography": False,
                "exclude_citations": False,
                "exclude_abstract": False,
                "exclude_small_matches": 0,
            },
        }
        return await self._request_json(
            "PUT", f"/submissions/{safe_id}/similarity", json_body=payload
        )

    async def get_similarity(self, submission_id: str) -> dict[str, Any]:
        """GET /api/v1/submissions/{id}/similarity."""
        safe_id = quote(submission_id.strip(), safe="")
        return await self._request_json("GET", f"/submissions/{safe_id}/similarity")

    async def create_viewer_url(
        self,
        submission_id: str,
        *,
        viewer_user_id: str,
        locale: str = "id-ID",
        viewer_default_permission_set: str = "INSTRUCTOR",
    ) -> dict[str, Any]:
        """POST /api/v1/submissions/{id}/viewer-url."""
        safe_id = quote(submission_id.strip(), safe="")
        payload = {
            "viewer_user_id": viewer_user_id,
            "locale": locale,
            "viewer_default_permission_set": viewer_default_permission_set,
        }
        return await self._request_json(
            "POST", f"/submissions/{safe_id}/viewer-url", json_body=payload
        )

    async def request_similarity_pdf(
        self,
        submission_id: str,
        *,
        view_settings: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """POST /api/v1/submissions/{id}/similarity/pdf (official TCA PDF export)."""
        safe_id = quote(submission_id.strip(), safe="")
        body = {"view_settings": view_settings} if view_settings else {}
        return await self._request_json(
            "POST", f"/submissions/{safe_id}/similarity/pdf", json_body=body
        )

    async def get_similarity_pdf_status(
        self, submission_id: str, pdf_id: str
    ) -> dict[str, Any]:
        """GET /api/v1/submissions/{id}/similarity/pdf/{pdf_id}/status."""
        safe_id = quote(submission_id.strip(), safe="")
        safe_pdf = quote(pdf_id.strip(), safe="")
        return await self._request_json(
            "GET", f"/submissions/{safe_id}/similarity/pdf/{safe_pdf}/status"
        )

    async def download_similarity_pdf(
        self, submission_id: str, pdf_id: str
    ) -> bytes:
        """GET /api/v1/submissions/{id}/similarity/pdf/{pdf_id} (returns PDF bytes)."""
        safe_id = quote(submission_id.strip(), safe="")
        safe_pdf = quote(pdf_id.strip(), safe="")
        resp = await self._send(
            "GET",
            f"/submissions/{safe_id}/similarity/pdf/{safe_pdf}",
            extra_headers={"Accept": "application/pdf"},
        )
        return resp.content
