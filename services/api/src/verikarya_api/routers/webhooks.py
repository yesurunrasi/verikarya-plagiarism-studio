"""Verified webhook receivers for TCA v1 (HMAC) and Copyleaks v3 / DrillBit v1 (token)."""

from __future__ import annotations

import hmac
import json
from datetime import UTC, datetime
from typing import Any

from external_plagiarism import CopyleaksV3Adapter, DrillBitV1Adapter
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tca_adapter import parse_tca_webhook_event, verify_tca_signature

from ..core.config import settings
from ..core.crypto import decrypt_provider_credentials
from ..infrastructure.database import (
    apply_rls_tenant_context,
    apply_rls_webhook_lookup_context,
    get_db,
)
from ..infrastructure.models import ScanJob, Tenant, TenantProviderConfig
from ..services.tca_sync_service import apply_tca_webhook_event

router = APIRouter(prefix="/v1/webhooks", tags=["Webhooks"])
MAX_WEBHOOK_BYTES = 1_048_576  # 1 MB DoS / OOM protection ceiling


async def _read_bounded_body(request: Request, limit: int) -> bytes:
    """Stream request body safely with strict byte cap before verification."""
    raw_len = request.headers.get("content-length")
    if raw_len:
        try:
            if int(raw_len) > limit:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Payload webhook melampaui batas maksimum 1 MB.",
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Payload webhook melampaui batas maksimum 1 MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def _verify_tenant_webhook_token(
    session: AsyncSession,
    *,
    tenant_slug: str,
    provider_code: str,
    provided_token: str | None,
) -> str:
    """Resolve tenant under scoped RLS and verify X-VeriKarya-Webhook-Token in constant time."""
    if not provided_token or not provided_token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header X-VeriKarya-Webhook-Token diperlukan.",
        )
    slug = tenant_slug.strip().lower()
    await apply_rls_webhook_lookup_context(session, tenant_slug=slug)
    tenant = (
        await session.execute(select(Tenant).where(Tenant.slug == slug))
    ).scalars().first()
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tenant webhook tidak valid.",
        )

    await apply_rls_tenant_context(session, tenant.id)
    cfg = (
        await session.execute(
            select(TenantProviderConfig).where(
                TenantProviderConfig.tenant_id == tenant.id,
                TenantProviderConfig.provider_code == provider_code,
                TenantProviderConfig.enabled.is_(True),
            )
        )
    ).scalars().first()
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Integrasi webhook '{provider_code}' belum aktif.",
        )

    try:
        creds = decrypt_provider_credentials(
            cfg.encrypted_credentials,
            cfg.encryption_nonce,
            tenant_id=tenant.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kredensial webhook tenant tidak dapat diverifikasi.",
        ) from exc

    expected = str(creds.get("webhook_secret") or "").strip()
    if not expected or not hmac.compare_digest(
        provided_token.strip().encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token otorisasi webhook tidak valid.",
        )
    return tenant.id


async def _update_external_scan_job(
    session: AsyncSession,
    *,
    tenant_id: str,
    external_scan_id: str,
    status_label: str,
) -> None:
    if not external_scan_id:
        return
    job = (
        await session.execute(
            select(ScanJob).where(
                ScanJob.tenant_id == tenant_id,
                ScanJob.external_scan_id == external_scan_id,
            )
        )
    ).scalars().first()
    if job is None:
        return
    now = datetime.now(UTC)
    if status_label.lower() in ("completed", "complete", "done"):
        job.status = "COMPLETED"
        job.stage_idx = 3
        job.progress_pct = 100
        job.completed_at = now
    elif status_label.lower() in ("error", "failed"):
        job.status = "FAILED"
        job.error_code = "EXTERNAL_PROVIDER_ERROR"
    job.updated_at = now
    await session.commit()


@router.post("/tca", status_code=status.HTTP_202_ACCEPTED)
async def receive_tca_webhook(
    request: Request,
    x_turnitin_signature: str | None = Header(default=None),
    x_turnitin_event_id: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Fail-closed HMAC-SHA256 verified receiver for TCA v1 callbacks with persistence."""
    if not settings.tca_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Integrasi Turnitin Core API (TCA v1) belum diaktifkan "
                "pada server ini."
            ),
        )
    raw_body = await _read_bounded_body(request, MAX_WEBHOOK_BYTES)
    if not x_turnitin_signature or not verify_tca_signature(
        raw_body, x_turnitin_signature, settings.tca_webhook_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tanda tangan HMAC X-Turnitin-Signature tidak valid.",
        )
    try:
        event = parse_tca_webhook_event(raw_body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return await apply_tca_webhook_event(
        session, event, event_id=x_turnitin_event_id
    )


@router.post(
    "/copyleaks/{tenant_slug}/{webhook_status}/{scan_id}",
    status_code=status.HTTP_202_ACCEPTED,
)
async def receive_copyleaks_webhook(
    tenant_slug: str,
    webhook_status: str,
    scan_id: str,
    request: Request,
    x_verikarya_webhook_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Receive and normalize Copyleaks v3 callback under scoped RLS & token check."""
    tenant_id = await _verify_tenant_webhook_token(
        session,
        tenant_slug=tenant_slug,
        provider_code="copyleaks",
        provided_token=x_verikarya_webhook_token,
    )
    raw_body = await _read_bounded_body(request, MAX_WEBHOOK_BYTES)
    try:
        payload = json.loads(raw_body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Payload harus berupa objek JSON.")
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    adapter = CopyleaksV3Adapter(email="", api_key="")
    normalized = adapter.normalize_webhook_payload(payload)
    await _update_external_scan_job(
        session,
        tenant_id=tenant_id,
        external_scan_id=normalized.external_scan_id or scan_id,
        status_label=webhook_status,
    )
    return {
        "status": "accepted",
        "provider": "copyleaks",
        "scan_id": normalized.external_scan_id or scan_id,
        "webhook_status": webhook_status,
        "similarity_pct": normalized.overall_similarity_pct,
        "matched_words": normalized.matched_words,
        "sources_count": len(normalized.sources),
    }


@router.put(
    "/drillbit/{tenant_slug}",
    status_code=status.HTTP_202_ACCEPTED,
)
async def receive_drillbit_webhook(
    tenant_slug: str,
    request: Request,
    x_verikarya_webhook_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Receive and normalize DrillBit v1 PUT callback under scoped RLS & token check."""
    tenant_id = await _verify_tenant_webhook_token(
        session,
        tenant_slug=tenant_slug,
        provider_code="drillbit",
        provided_token=x_verikarya_webhook_token,
    )
    raw_body = await _read_bounded_body(request, MAX_WEBHOOK_BYTES)
    try:
        payload = json.loads(raw_body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Payload harus berupa objek JSON.")
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    adapter = DrillBitV1Adapter(api_key="")
    normalized = adapter.normalize_webhook_payload(payload)
    await _update_external_scan_job(
        session,
        tenant_id=tenant_id,
        external_scan_id=normalized.external_scan_id,
        status_label="completed",
    )
    return {
        "status": "accepted",
        "provider": "drillbit",
        "scan_id": normalized.external_scan_id,
        "similarity_pct": normalized.overall_similarity_pct,
        "matched_words": normalized.matched_words,
        "sources_count": len(normalized.sources),
    }
