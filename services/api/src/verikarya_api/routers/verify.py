"""Public cryptographic receipt & SHA-256 verification endpoint (QR scan destination)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..infrastructure.database import get_db
from ..repositories.submission_repo import get_report_by_receipt_code
from ..schemas.api_schemas import PublicVerifyResponse
from ..services.report_service import evaluate_report_metrics, evaluate_unfiltered_similarity

router = APIRouter(prefix="/v1/verify", tags=["Public Verification"])


@router.get("/{receipt_code}", response_model=PublicVerifyResponse)
async def verify_receipt_publicly(
    receipt_code: str,
    session: AsyncSession = Depends(get_db),
) -> PublicVerifyResponse:
    cleaned = receipt_code.strip().upper()
    if len(cleaned) < 6 or len(cleaned) > 64:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kode sertifikat tidak ditemukan.")

    report = await get_report_by_receipt_code(session, cleaned)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kode sertifikat tidak ditemukan.")

    cfg, metrics = evaluate_report_metrics(report)
    unfiltered_pct = evaluate_unfiltered_similarity(report)
    sub = report.submission
    return PublicVerifyResponse(
        valid=True,
        receipt_code=report.receipt_code,
        numeric_submission_id=sub.numeric_submission_id,
        title=sub.title,
        author_name=sub.author_name,
        faculty=sub.faculty,
        original_filename=sub.original_filename,
        word_count=sub.word_count,
        char_count=sub.char_count,
        similarity_index_pct=metrics.similarity_index_pct,
        unfiltered_similarity_pct=unfiltered_pct,
        excluded_source_count=len(cfg.excluded_source_ids),
        excluded_span_count=len(cfg.excluded_span_ids),
        exclude_quotes=cfg.exclude_quotes,
        exclude_bibliography=cfg.exclude_bibliography,
        exclude_citations=cfg.exclude_citations,
        exclude_abstract=cfg.exclude_abstract,
        exclude_small_match_words=cfg.exclude_small_match_words,
        exclude_small_match_pct=cfg.exclude_small_match_pct,
        internet_sources_pct=metrics.internet_sources_pct,
        publications_pct=metrics.publications_pct,
        student_papers_pct=metrics.student_papers_pct,
        ai_display_label=str(
            getattr(report, "ai_display_label", "N/A") or "N/A"
        ),
        deposit_policy=sub.deposit_policy,
        sha256_hash=sub.sha256_hash,
        submitted_at=sub.created_at,
    )
