"""1:1 Turnitin PDF Export routes (Current View Originality Report PDF & Digital Receipt PDF)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from turnitin_pdf import convert_docx_bytes_to_pdf_bytes

from ..core.config import settings
from ..core.security import AuthenticatedUser, build_content_disposition, get_current_user
from ..infrastructure.database import get_db
from ..infrastructure.storage import SubmissionFileStore
from ..repositories.submission_repo import get_report_for_user
from ..services.report_service import (
    render_turnitin_ai_writing_report_pdf,
    render_turnitin_current_view_pdf,
    render_turnitin_digital_receipt_pdf,
)

router = APIRouter(prefix="/v1/reports", tags=["Exports"])

_DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


async def _load_original_pdf_bytes(
    file_store: SubmissionFileStore,
    mime_type: str,
    storage_key: str,
) -> bytes | None:
    if mime_type == "application/pdf":
        return await asyncio.to_thread(file_store.read, storage_key)
    if mime_type == _DOCX_MIME and settings.enable_docx_to_pdf:
        raw_docx = await asyncio.to_thread(file_store.read, storage_key)
        if raw_docx:
            return await asyncio.to_thread(
                convert_docx_bytes_to_pdf_bytes, raw_docx, enabled=True
            )
    return None


@router.get("/{report_id}/export/pdf")
async def export_turnitin_originality_pdf(
    request: Request,
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Turnitin Download Menu Option 1: Current View (1:1 Integrity Report PDF)."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laporan tidak ditemukan.",
        )

    file_store: SubmissionFileStore = request.app.state.file_store
    original_pdf = await _load_original_pdf_bytes(
        file_store,
        report.submission.mime_type,
        report.submission.storage_object_key,
    )
    pdf_bytes = await asyncio.to_thread(
        render_turnitin_current_view_pdf, report, original_pdf_bytes=original_pdf
    )
    stem = Path(report.submission.original_filename).stem
    out_name = (
        f"VeriKarya_Originality_Report_{stem}_"
        f"{report.submission.numeric_submission_id}.pdf"
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": build_content_disposition(out_name),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/{report_id}/export/ai-pdf")
async def export_turnitin_ai_writing_pdf(
    request: Request,
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Turnitin Download Menu Option 2: 1:1 AI Writing Report PDF (Aug 2026 spec)."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laporan tidak ditemukan.",
        )

    file_store: SubmissionFileStore = request.app.state.file_store
    original_pdf = await _load_original_pdf_bytes(
        file_store,
        report.submission.mime_type,
        report.submission.storage_object_key,
    )
    pdf_bytes = await asyncio.to_thread(
        render_turnitin_ai_writing_report_pdf,
        report,
        original_pdf_bytes=original_pdf,
    )
    stem = Path(report.submission.original_filename).stem
    out_name = (
        f"VeriKarya_AI_Writing_Report_{stem}_"
        f"{report.submission.numeric_submission_id}.pdf"
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": build_content_disposition(out_name),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/{report_id}/export/receipt")
async def export_turnitin_digital_receipt_pdf(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Turnitin Download Menu Option 3: 1:1 Digital Receipt PDF with QR Verification."""
    report = await get_report_for_user(session, report_id, current_user)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laporan tidak ditemukan.",
        )

    pdf_bytes = await asyncio.to_thread(render_turnitin_digital_receipt_pdf, report)
    out_name = f"VeriKarya_Digital_Receipt_{report.submission.numeric_submission_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": build_content_disposition(out_name),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
