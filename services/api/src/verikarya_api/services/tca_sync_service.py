"""Official Turnitin Core API (TCA v1) live sync, EULA, async PDF polling & RLS-safe webhooks."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tca_adapter import TcaV1Client, TcaWebhookEvent

from ..core.config import settings
from ..core.crypto import decrypt_provider_credentials
from ..core.security import AuthenticatedUser
from ..infrastructure.database import (
    apply_rls_tenant_context,
    apply_rls_webhook_lookup_context,
)
from ..infrastructure.models import (
    ReportAuditLog,
    SimilarityReport,
    TenantProviderConfig,
)


def is_tca_configured() -> bool:
    """Return True when global official Turnitin Core API credentials are configured."""
    return bool(settings.tca_base_url.strip() and settings.tca_api_key.strip())


async def resolve_tca_credentials(
    session: AsyncSession | None, tenant_id: str | None
) -> tuple[str, str]:
    """Resolve per-tenant AES-256-GCM TCA credentials first, falling back to server env."""
    if session is not None and tenant_id:
        await apply_rls_tenant_context(session, tenant_id)
        row = (
            await session.execute(
                select(TenantProviderConfig).where(
                    TenantProviderConfig.tenant_id == tenant_id,
                    TenantProviderConfig.provider_code == "turnitin_tca",
                    TenantProviderConfig.enabled.is_(True),
                )
            )
        ).scalars().first()
        if row is not None and row.base_url:
            creds = decrypt_provider_credentials(
                row.encrypted_credentials,
                row.encryption_nonce,
                tenant_id=tenant_id,
            )
            api_key = str(creds.get("api_key") or "").strip()
            if api_key:
                return (row.base_url.strip(), api_key)

    if is_tca_configured():
        return (settings.tca_base_url.strip(), settings.tca_api_key.strip())
    raise ValueError(
        "Turnitin Core API (TCA v1) belum dikonfigurasi. "
        "Set VERIKARYA_TCA_BASE_URL dan VERIKARYA_TCA_API_KEY atau simpan kredensial tenant."
    )


def _build_tca_client(
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> TcaV1Client:
    resolved_url = (base_url or settings.tca_base_url).strip()
    resolved_key = (api_key or settings.tca_api_key).strip()
    if not (resolved_url and resolved_key):
        raise ValueError(
            "Turnitin Core API (TCA v1) belum dikonfigurasi. "
            "Set VERIKARYA_TCA_BASE_URL dan VERIKARYA_TCA_API_KEY."
        )
    return TcaV1Client(
        base_url=resolved_url,
        api_key=resolved_key,
        integration_name=settings.tca_integration_name.strip() or "VeriKarya",
        integration_version=settings.tca_integration_version.strip() or "6.0.0",
        transport=transport,
    )


async def sync_report_with_tca(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    raw_bytes: bytes,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, object]:
    """Submit or refresh a VeriKarya report against official Turnitin Core API v1."""
    await apply_rls_tenant_context(session, user.tenant_id)
    base_url, api_key = await resolve_tca_credentials(session, user.tenant_id)
    sub = report.submission
    overall_pct: int | None = None

    async with _build_tca_client(
        base_url=base_url, api_key=api_key, transport=transport
    ) as client:
        tca_sub_id = report.tca_submission_id
        if not tca_sub_id:
            created = await client.create_submission(
                owner=sub.user_id,
                submitter=user.user_id,
                title=sub.title[:200],
            )
            tca_sub_id = str(created.get("id") or "")
            if not tca_sub_id:
                raise RuntimeError("TCA v1 tidak mengembalikan submission ID.")
            await client.upload_original(
                tca_sub_id, sub.original_filename, raw_bytes
            )
            index_repo = sub.deposit_policy == "INSTITUTION_ONLY"
            await client.request_similarity(
                tca_sub_id,
                indexing_settings={"add_to_index": index_repo},
            )
            report.tca_submission_id = tca_sub_id
            report.tca_status = "PROCESSING"
            detail = (
                "Naskah dikirim ke Turnitin Core API (TCA v1) dan sedang diproses."
            )
        else:
            sim_resp = await client.get_similarity(tca_sub_id)
            tca_status = str(sim_resp.get("status") or "PROCESSING").upper()
            report.tca_status = tca_status
            raw_overall = sim_resp.get("overall_match_percentage")
            if isinstance(raw_overall, (int, float)):
                overall_pct = int(round(raw_overall))
                report.similarity_index_pct = max(0, min(100, overall_pct))
            detail = f"Status Turnitin Core API (TCA v1): {tca_status}."

    report.updated_at = datetime.now(UTC)
    session.add(
        ReportAuditLog(
            report_id=report.id,
            actor_user_id=user.user_id,
            actor_name=user.full_name,
            action_type="TCA_SYNC",
            source_id=str(report.tca_submission_id or "tca-v1"),
            source_title="Turnitin Core API (TCA v1)",
            reason=detail,
            score_before=report.similarity_index_pct,
            score_after=(
                overall_pct
                if overall_pct is not None
                else report.similarity_index_pct
            ),
        )
    )
    await session.commit()
    return {
        "report_id": report.id,
        "tca_submission_id": str(report.tca_submission_id or ""),
        "tca_status": str(report.tca_status or "PROCESSING"),
        "overall_match_percentage": overall_pct,
        "detail": detail,
    }


async def accept_tca_eula_for_user(
    session: AsyncSession,
    user: AuthenticatedUser,
    *,
    version: str = "v1beta",
    language: str = "id-ID",
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, object]:
    """Record explicit user acceptance of Turnitin EULA via TCA v1."""
    base_url, api_key = await resolve_tca_credentials(session, user.tenant_id)
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    async with _build_tca_client(
        base_url=base_url, api_key=api_key, transport=transport
    ) as client:
        resp = await client.accept_eula(
            version=version,
            user_id=user.user_id,
            accepted_timestamp=ts,
            language=language,
        )
    return {
        "accepted": True,
        "version": version,
        "accepted_timestamp": ts,
        "raw": resp,
    }


async def create_tca_viewer_launch_url(
    report: SimilarityReport,
    viewer_user_id: str,
    *,
    session: AsyncSession | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, str]:
    """Generate a single-use Turnitin Cloud Viewer launch URL for a synced report."""
    if not report.tca_submission_id:
        raise ValueError(
            "Laporan ini belum disinkronkan ke Turnitin Core API (TCA v1)."
        )
    base_url, api_key = await resolve_tca_credentials(session, report.tenant_id)
    async with _build_tca_client(
        base_url=base_url, api_key=api_key, transport=transport
    ) as client:
        resp = await client.create_viewer_url(
            report.tca_submission_id, viewer_user_id=viewer_user_id
        )
    viewer_url = str(resp.get("viewer_url") or resp.get("url") or "").strip()
    if not viewer_url.startswith("https://"):
        raise RuntimeError("TCA v1 tidak mengembalikan viewer_url HTTPS yang valid.")
    return {
        "report_id": report.id,
        "tca_submission_id": report.tca_submission_id,
        "viewer_url": viewer_url,
    }


async def export_tca_official_pdf(
    report: SimilarityReport,
    *,
    session: AsyncSession | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    max_polls: int = 15,
    poll_interval_seconds: float = 2.0,
) -> bytes:
    """Request, poll with bounded backoff, and download official Turnitin Similarity PDF."""
    if not report.tca_submission_id:
        raise ValueError(
            "Laporan ini belum disinkronkan ke Turnitin Core API (TCA v1)."
        )
    base_url, api_key = await resolve_tca_credentials(session, report.tenant_id)
    async with _build_tca_client(
        base_url=base_url, api_key=api_key, transport=transport
    ) as client:
        req = await client.request_similarity_pdf(report.tca_submission_id)
        pdf_id = str(req.get("pdf_id") or req.get("id") or "").strip()
        if not pdf_id:
            raise RuntimeError("TCA v1 tidak mengembalikan pdf_id.")

        status_str = "PROCESSING"
        delay = max(0.0, poll_interval_seconds)
        for attempt in range(max(1, max_polls)):
            st = await client.get_similarity_pdf_status(
                report.tca_submission_id, pdf_id
            )
            status_str = str(st.get("status") or "").upper()
            if status_str in ("COMPLETE", "COMPLETED", "READY"):
                return await client.download_similarity_pdf(
                    report.tca_submission_id, pdf_id
                )
            if status_str in ("ERROR", "FAILED"):
                raise RuntimeError(
                    f"Pembuatan PDF resmi Turnitin gagal (status: {status_str})."
                )
            if attempt + 1 < max_polls and delay > 0:
                await asyncio.sleep(min(8.0, delay))
                delay = min(8.0, delay * 1.4)

        raise RuntimeError(
            f"PDF resmi Turnitin masih diproses setelah {max_polls} pengecekan "
            f"(status terakhir: {status_str or 'PROCESSING'})."
        )


async def apply_tca_webhook_event(
    session: AsyncSession,
    event: TcaWebhookEvent,
    *,
    event_id: str | None = None,
) -> dict[str, str]:
    """Persist verified TCA webhook state changes under PostgreSQL FORCE RLS with dedupe."""
    computed_eid = (event_id or event.delivery_id or "").strip()
    if not computed_eid:
        raw_sig = json.dumps(
            {
                "event": event.event_type,
                "sub": event.submission_id,
                "payload": dict(event.raw),
            },
            sort_keys=True,
            default=str,
        )
        computed_eid = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()[:32]

    # Bind scoped lookup GUC BEFORE SELECT so verikarya_app can locate the report under FORCE RLS
    await apply_rls_webhook_lookup_context(session, lookup_ref=event.submission_id)

    stmt = select(SimilarityReport).where(
        (SimilarityReport.tca_submission_id == event.submission_id)
        | (SimilarityReport.submission_id == event.submission_id)
    )
    report = (await session.execute(stmt)).scalars().first()
    if report is None:
        return {
            "status": "accepted_unmatched",
            "event_type": event.event_type,
            "submission_id": event.submission_id,
        }

    if report.tca_last_event_id == computed_eid:
        return {
            "status": "duplicate_ignored",
            "event_type": event.event_type,
            "submission_id": event.submission_id,
        }

    await apply_rls_tenant_context(session, report.tenant_id)
    score_before = report.similarity_index_pct
    report.tca_submission_id = report.tca_submission_id or event.submission_id
    report.tca_status = event.event_type.upper()[:48]
    report.tca_last_event_id = computed_eid
    report.updated_at = datetime.now(UTC)

    raw_pct = event.raw.get("overall_match_percentage")
    score_after = (
        max(0, min(100, int(round(raw_pct))))
        if isinstance(raw_pct, (int, float))
        else score_before
    )
    if (
        isinstance(raw_pct, (int, float))
        and event.event_type.upper() == "SIMILARITY_COMPLETE"
    ):
        report.similarity_index_pct = score_after

    session.add(
        ReportAuditLog(
            report_id=report.id,
            actor_user_id="system-tca-webhook",
            actor_name="Turnitin Core API Webhook",
            action_type="TCA_WEBHOOK",
            source_id=event.submission_id[:64],
            source_title=f"TCA Event: {event.event_type}",
            reason=f"Callback resmi Turnitin diterima (event_id={computed_eid[:16]}).",
            score_before=score_before,
            score_after=score_after,
        )
    )
    await session.commit()
    return {
        "status": "accepted",
        "event_type": event.event_type,
        "submission_id": event.submission_id,
    }
