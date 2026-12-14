"""Similarity report inspection, filtering, exclusions, rescan & TCA JSON."""

from __future__ import annotations

import asyncio
import json
import uuid

import httpx
from citation_auditor import (
    audit_citation_consistency,
    extract_citations_from_text,
    verify_citations,
)
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from tca_adapter import TcaEulaRequiredError

from ..core.config import settings
from ..core.security import (
    AuthenticatedUser,
    build_content_disposition,
    get_current_user,
    require_reviewer_role,
)
from ..infrastructure.database import get_db
from ..infrastructure.models import CitationAuditRow
from ..infrastructure.storage import SubmissionFileStore
from ..repositories.submission_repo import (
    get_report_for_user,
    get_tenant_by_id,
)
from ..schemas.api_schemas import (
    CitationAuditDTO,
    ExcludeSourceRequest,
    FilterPatchRequest,
    FullReportResponse,
    ScanJobAcceptedResponse,
    TcaSimilarityReportResponse,
    TcaSyncResponse,
    TcaViewerUrlResponse,
)
from ..services.job_queue import JobQueueOverloadedError, ScanJobRegistry, ScanJobState
from ..services.report_service import (
    apply_filter_update,
    exclude_source_with_audit,
    exclude_span_with_audit,
    restore_all_exclusions,
    restore_excluded_source,
    restore_excluded_span,
    serialize_full_report,
    serialize_tca_similarity_report,
)
from ..services.scan_service import rescan_existing_submission
from ..services.tca_sync_service import (
    accept_tca_eula_for_user,
    create_tca_viewer_launch_url,
    export_tca_official_pdf,
    is_tca_configured,
    sync_report_with_tca,
)

router = APIRouter(prefix="/v1/reports", tags=["Reports"])

_NOT_FOUND_MSG = "Laporan tidak ditemukan."


@router.get("/{report_id}", response_model=FullReportResponse)
async def get_report(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    return serialize_full_report(report, tenant=tenant)


@router.get("/{report_id}/tca-format", response_model=TcaSimilarityReportResponse)
async def get_report_tca_format(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> TcaSimilarityReportResponse:
    """Return report serialized in Turnitin Core API (TCA v1) JSON contract."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    return serialize_tca_similarity_report(report)


@router.post("/{report_id}/tca/sync", response_model=TcaSyncResponse)
async def sync_report_tca(
    request: Request,
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> TcaSyncResponse:
    """Tier-1 1:1 Official Turnitin Core API (TCA v1) live submission & status sync."""
    if not is_tca_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Turnitin Core API (TCA v1) belum dikonfigurasi pada server "
                "(set VERIKARYA_TCA_BASE_URL dan VERIKARYA_TCA_API_KEY)."
            ),
        )
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    file_store: SubmissionFileStore = request.app.state.file_store
    raw_bytes = await asyncio.to_thread(
        file_store.read, report.submission.storage_object_key
    )
    if raw_bytes is None:
        raw_bytes = report.submission.extracted_text.encode("utf-8")
    try:
        res = await sync_report_with_tca(session, report, current_user, raw_bytes)
    except TcaEulaRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_451_UNAVAILABLE_FOR_LEGAL_REASONS,
            detail={
                "code": "TCA_EULA_REQUIRED",
                "message": "Persetujuan EULA Turnitin diperlukan sebelum pengiriman.",
                "eula_version": "v1beta",
                "raw": exc.detail[:200],
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gagal berkomunikasi dengan Turnitin Core API (TCA v1).",
        ) from exc
    raw_overall = res.get("overall_match_percentage")
    overall_int = (
        int(raw_overall) if isinstance(raw_overall, (int, float)) else None
    )
    return TcaSyncResponse(
        report_id=str(res["report_id"]),
        tca_submission_id=str(res["tca_submission_id"]),
        tca_status=str(res["tca_status"]),
        overall_match_percentage=overall_int,
        detail=str(res["detail"]),
    )


@router.post("/{report_id}/tca/accept-eula")
async def accept_report_tca_eula(
    report_id: str,
    version: str = "v1beta",
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Accept Turnitin Core API (TCA v1) EULA on behalf of the authenticated reviewer."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    try:
        return await accept_tca_eula_for_user(
            session, current_user, version=version
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gagal merekam persetujuan EULA Turnitin.",
        ) from exc


@router.get("/{report_id}/tca/viewer-url", response_model=TcaViewerUrlResponse)
async def get_report_tca_viewer_url(
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> TcaViewerUrlResponse:
    """Create a single-use Turnitin Cloud Viewer launch URL for a TCA-synced report."""
    if not is_tca_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Turnitin Core API (TCA v1) belum dikonfigurasi pada server.",
        )
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    try:
        res = await create_tca_viewer_launch_url(report, current_user.user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gagal membuat tautan Turnitin Cloud Viewer.",
        ) from exc
    return TcaViewerUrlResponse(**res)


@router.get("/{report_id}/tca/pdf")
async def download_report_tca_official_pdf(
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Download the official Turnitin-generated Similarity Report PDF via TCA v1."""
    if not is_tca_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Turnitin Core API (TCA v1) belum dikonfigurasi pada server.",
        )
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    try:
        pdf_bytes = await export_tca_official_pdf(report)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc) or "Gagal mengunduh PDF resmi Turnitin.",
        ) from exc
    out_name = f"Turnitin_Official_{report.submission.numeric_submission_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": build_content_disposition(out_name),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/{report_id}/rescan/async",
    response_model=ScanJobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def rescan_report_async(
    request: Request,
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> ScanJobAcceptedResponse:
    """Async Turnitin 'New Report' rescan (202 Accepted + durable SSE progress)."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )

    registry: ScanJobRegistry = request.app.state.scan_jobs
    session_maker = request.app.state.session_maker
    new_job_id = str(uuid.uuid4())
    db_job, _ = await registry.persist_new_db_job(
        session,
        current_user,
        job_id=new_job_id,
        engine_mode="verikarya_sovereign_v6",
    )

    async def _runner(job: ScanJobState) -> None:
        try:
            async with session_maker() as bg_session:
                loaded = await get_report_for_user(bg_session, report_id, current_user)
                if loaded is None:
                    registry.mark_failed(job, _NOT_FOUND_MSG)
                    return
                registry.emit_stage(
                    job,
                    stage_idx=1,
                    stage="STAGE_1_RETRIEVAL",
                    label="Memindai ulang korpus lokal, daring & AI",
                    progress_pct=45,
                )
                updated = await rescan_existing_submission(
                    bg_session, loaded, current_user
                )
                await registry.update_db_job_state(
                    session_maker,
                    job.job_id,
                    current_user.tenant_id,
                    status="COMPLETED",
                    stage_idx=3,
                    progress_pct=100,
                    submission_id=updated.submission_id,
                    report_id=updated.id,
                    completed=True,
                )
                registry.mark_complete(
                    job,
                    submission_id=updated.submission_id,
                    report_id=updated.id,
                    similarity_index_pct=updated.similarity_index_pct,
                    word_count=updated.submission.word_count,
                )
        except Exception:
            err_msg = "Pemindaian ulang gagal diproses oleh server."
            await registry.update_db_job_state(
                session_maker,
                job.job_id,
                current_user.tenant_id,
                status="FAILED",
                error_code="RESCAN_FAILED",
                error_detail=err_msg,
                completed=True,
            )
            registry.mark_failed(job, err_msg)

    try:
        job = registry.start_background_job(
            current_user, _runner, job_id=db_job.id
        )
    except JobQueueOverloadedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
            headers={"Retry-After": "5"},
        ) from exc
    return ScanJobAcceptedResponse(
        job_id=job.job_id,
        status=job.status,
        events_url=f"/v1/submissions/jobs/{job.job_id}/events",
    )


@router.post("/{report_id}/rescan", response_model=FullReportResponse)
async def rescan_report(
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    """Turnitin 'New Report': re-scan manuscript across Tri-Corpus Retriever v2."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    await rescan_existing_submission(session, report, current_user)
    reloaded = await get_report_for_user(session, report_id, current_user)
    if reloaded is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gagal memuat ulang laporan setelah pemindaian ulang.",
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    return serialize_full_report(reloaded, tenant=tenant)


@router.patch("/{report_id}/filters", response_model=FullReportResponse)
async def patch_report_filters(
    report_id: str,
    payload: FilterPatchRequest,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    try:
        return await apply_filter_update(
            session,
            report,
            tenant=tenant,
            exclude_quotes=payload.exclude_quotes,
            exclude_bibliography=payload.exclude_bibliography,
            exclude_citations=payload.exclude_citations,
            exclude_abstract=payload.exclude_abstract,
            exclude_small_match_words=payload.exclude_small_match_words,
            exclude_small_match_pct=payload.exclude_small_match_pct,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/{report_id}/sources/{source_id}/exclude",
    response_model=FullReportResponse,
)
async def exclude_source(
    report_id: str,
    source_id: str,
    payload: ExcludeSourceRequest,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    try:
        return await exclude_source_with_audit(
            session,
            report,
            current_user,
            source_id,
            payload.reason,
            tenant=tenant,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sumber tidak ditemukan pada laporan ini.",
        ) from exc


@router.delete(
    "/{report_id}/sources/{source_id}/exclude",
    response_model=FullReportResponse,
)
async def restore_source(
    report_id: str,
    source_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    try:
        return await restore_excluded_source(
            session, report, current_user, source_id, tenant=tenant
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sumber tidak ditemukan pada laporan ini.",
        ) from exc


@router.post(
    "/{report_id}/spans/{span_id}/exclude",
    response_model=FullReportResponse,
)
async def exclude_span(
    report_id: str,
    span_id: str,
    payload: ExcludeSourceRequest,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    """Turnitin 'Exclude Match' parity: exclude a single matched span."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    try:
        return await exclude_span_with_audit(
            session,
            report,
            current_user,
            span_id,
            payload.reason,
            tenant=tenant,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Blok kecocokan tidak ditemukan pada laporan ini.",
        ) from exc


@router.delete(
    "/{report_id}/spans/{span_id}/exclude",
    response_model=FullReportResponse,
)
async def restore_span(
    report_id: str,
    span_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    try:
        return await restore_excluded_span(
            session, report, current_user, span_id, tenant=tenant
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Blok kecocokan tidak ditemukan pada laporan ini.",
        ) from exc


@router.post(
    "/{report_id}/exclusions/restore-all",
    response_model=FullReportResponse,
)
async def restore_all_report_exclusions(
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    """Turnitin 'Include All' parity: restore all excluded sources and spans."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    return await restore_all_exclusions(
        session, report, current_user, tenant=tenant
    )


@router.get("/{report_id}/citations", response_model=list[CitationAuditDTO])
async def get_report_citations(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[CitationAuditDTO]:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )
    return [
        CitationAuditDTO(
            id=c.id,
            raw_reference=c.raw_reference,
            doi=c.doi,
            status=c.status,
            status_label=c.status_label,
            evidence=c.evidence,
        )
        for c in report.submission.citations
    ]


@router.post(
    "/{report_id}/citations/reverify", response_model=list[CitationAuditDTO]
)
async def reverify_report_citations(
    report_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> list[CitationAuditDTO]:
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND_MSG
        )

    sub = report.submission

    def _extract_and_audit_sync(text: str) -> tuple[list[object], str]:
        cites = extract_citations_from_text(text)
        cons = audit_citation_consistency(text, cites)
        cons_json = json.dumps(
            {
                "in_text_citations_found": cons.in_text_citations_found,
                "bibliography_entries_found": cons.bibliography_entries_found,
                "missing_in_bibliography": list(cons.missing_in_bibliography),
                "uncited_in_body": list(cons.uncited_in_body),
            },
            ensure_ascii=False,
        )
        return (list(cites), cons_json)

    extracted_raw, consistency_json = await asyncio.to_thread(
        _extract_and_audit_sync, sub.extracted_text
    )
    verified = await verify_citations(
        extracted_raw,  # type: ignore[arg-type]
        enable_live_http=settings.enable_live_external_apis,
    )
    sub.citation_consistency_json = consistency_json

    await session.execute(
        delete(CitationAuditRow).where(CitationAuditRow.submission_id == sub.id)
    )
    new_rows: list[CitationAuditRow] = []
    for item in verified:
        row = CitationAuditRow(
            submission_id=sub.id,
            raw_reference=item.raw_reference,
            doi=item.doi,
            status=item.status,
            status_label=item.status_label,
            evidence=item.evidence,
        )
        session.add(row)
        new_rows.append(row)
    await session.commit()

    return [
        CitationAuditDTO(
            id=r.id,
            raw_reference=r.raw_reference,
            doi=r.doi,
            status=r.status,
            status_label=r.status_label,
            evidence=r.evidence,
        )
        for r in new_rows
    ]
