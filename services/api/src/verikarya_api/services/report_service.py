"""Transactional report filter, exclusion & restoration workflows (+ facade)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from similarity_core import TurnitinMetrics
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import AuthenticatedUser
from ..infrastructure.models import ReportAuditLog, SimilarityReport, Tenant
from ..schemas.api_schemas import FullReportResponse
from .report_serializers import (
    build_filter_config,
    evaluate_report_metrics,
    evaluate_unfiltered_similarity,
    render_turnitin_ai_writing_report_pdf,
    render_turnitin_current_view_pdf,
    render_turnitin_digital_receipt_pdf,
    serialize_full_report,
    serialize_tca_similarity_report,
)


def _sync_report_metrics(
    report: SimilarityReport, metrics: TurnitinMetrics
) -> None:
    report.similarity_index_pct = metrics.similarity_index_pct
    report.internet_sources_pct = metrics.internet_sources_pct
    report.publications_pct = metrics.publications_pct
    report.student_papers_pct = metrics.student_papers_pct
    report.updated_at = datetime.now(UTC)


async def apply_filter_update(
    session: AsyncSession,
    report: SimilarityReport,
    *,
    tenant: Tenant | None = None,
    exclude_quotes: bool | None,
    exclude_bibliography: bool | None,
    exclude_citations: bool | None,
    exclude_abstract: bool | None = None,
    exclude_small_match_words: int | None,
    exclude_small_match_pct: int | None = None,
) -> FullReportResponse:
    max_words_cap = (
        int(tenant.max_exclude_small_match_words) if tenant is not None else 40
    )
    if (
        exclude_small_match_words is not None
        and exclude_small_match_words > max_words_cap
    ):
        raise ValueError(
            "Nilai exclude_small_match_words melampaui batas kebijakan "
            f"institusi ({max_words_cap} kata)."
        )

    if exclude_quotes is not None:
        report.exclude_quotes = exclude_quotes
    if exclude_bibliography is not None:
        report.exclude_bibliography = exclude_bibliography
    if exclude_citations is not None:
        report.exclude_citations = exclude_citations
    if exclude_abstract is not None:
        report.exclude_abstract = exclude_abstract
    if exclude_small_match_words is not None:
        report.exclude_small_match_words = exclude_small_match_words
    if exclude_small_match_pct is not None:
        report.exclude_small_match_pct = exclude_small_match_pct

    cfg, metrics = evaluate_report_metrics(report)
    _sync_report_metrics(report, metrics)
    await session.commit()
    return serialize_full_report(
        report, tenant=tenant, precomputed=(cfg, metrics)
    )


async def _mutate_source_exclusion(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    source_id: str,
    *,
    tenant: Tenant | None = None,
    exclude: bool,
    reason: str,
) -> FullReportResponse:
    valid_sources = {sp.corpus_id for sp in report.spans}
    if len(source_id) > 64 or source_id not in valid_sources:
        raise KeyError(source_id)

    excluded: list[str] = json.loads(report.excluded_source_ids_json or "[]")
    already_excluded = source_id in excluded
    if exclude == already_excluded:
        return serialize_full_report(report, tenant=tenant)

    _, before_metrics = evaluate_report_metrics(report)
    src_title = next(
        (sp.source_title for sp in report.spans if sp.corpus_id == source_id),
        source_id,
    )
    if exclude:
        excluded.append(source_id)
    else:
        excluded = [sid for sid in excluded if sid != source_id]
    report.excluded_source_ids_json = json.dumps(excluded)

    after_cfg, after_metrics = evaluate_report_metrics(report)
    _sync_report_metrics(report, after_metrics)

    log = ReportAuditLog(
        report_id=report.id,
        actor_user_id=user.user_id,
        actor_name=user.full_name,
        action_type="EXCLUDE_SOURCE" if exclude else "RESTORE_SOURCE",
        source_id=source_id,
        source_title=src_title,
        reason=reason.strip(),
        score_before=before_metrics.similarity_index_pct,
        score_after=after_metrics.similarity_index_pct,
    )
    session.add(log)
    report.audit_logs.append(log)
    await session.commit()
    return serialize_full_report(
        report, tenant=tenant, precomputed=(after_cfg, after_metrics)
    )


async def exclude_source_with_audit(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    source_id: str,
    reason: str,
    *,
    tenant: Tenant | None = None,
) -> FullReportResponse:
    return await _mutate_source_exclusion(
        session,
        report,
        user,
        source_id,
        tenant=tenant,
        exclude=True,
        reason=reason,
    )


async def restore_excluded_source(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    source_id: str,
    *,
    tenant: Tenant | None = None,
) -> FullReportResponse:
    return await _mutate_source_exclusion(
        session,
        report,
        user,
        source_id,
        tenant=tenant,
        exclude=False,
        reason="Sumber dipulihkan ke perhitungan skor kemiripan.",
    )


async def _mutate_span_exclusion(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    span_id: str,
    *,
    tenant: Tenant | None = None,
    exclude: bool,
    reason: str,
) -> FullReportResponse:
    span_row = next((sp for sp in report.spans if sp.span_id == span_id), None)
    if len(span_id) > 64 or span_row is None:
        raise KeyError(span_id)

    excluded: list[str] = json.loads(report.excluded_span_ids_json or "[]")
    already_excluded = span_id in excluded
    if exclude == already_excluded:
        return serialize_full_report(report, tenant=tenant)

    _, before_metrics = evaluate_report_metrics(report)
    if exclude:
        excluded.append(span_id)
    else:
        excluded = [sid for sid in excluded if sid != span_id]
    report.excluded_span_ids_json = json.dumps(excluded)

    after_cfg, after_metrics = evaluate_report_metrics(report)
    _sync_report_metrics(report, after_metrics)

    label = f"{span_row.source_domain} · {span_row.matched_text[:60]}"
    log = ReportAuditLog(
        report_id=report.id,
        actor_user_id=user.user_id,
        actor_name=user.full_name,
        action_type="EXCLUDE_SPAN" if exclude else "RESTORE_SPAN",
        source_id=span_id,
        source_title=label,
        reason=reason.strip(),
        score_before=before_metrics.similarity_index_pct,
        score_after=after_metrics.similarity_index_pct,
    )
    session.add(log)
    report.audit_logs.append(log)
    await session.commit()
    return serialize_full_report(
        report, tenant=tenant, precomputed=(after_cfg, after_metrics)
    )


async def exclude_span_with_audit(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    span_id: str,
    reason: str,
    *,
    tenant: Tenant | None = None,
) -> FullReportResponse:
    return await _mutate_span_exclusion(
        session,
        report,
        user,
        span_id,
        tenant=tenant,
        exclude=True,
        reason=reason,
    )


async def restore_excluded_span(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    span_id: str,
    *,
    tenant: Tenant | None = None,
) -> FullReportResponse:
    return await _mutate_span_exclusion(
        session,
        report,
        user,
        span_id,
        tenant=tenant,
        exclude=False,
        reason="Blok teks dipulihkan ke perhitungan skor kemiripan.",
    )


async def restore_all_exclusions(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    *,
    tenant: Tenant | None = None,
) -> FullReportResponse:
    """Turnitin 'Include All' parity: clear all excluded sources and spans."""
    excluded_sources = json.loads(report.excluded_source_ids_json or "[]")
    excluded_spans = json.loads(report.excluded_span_ids_json or "[]")
    if not excluded_sources and not excluded_spans:
        return serialize_full_report(report, tenant=tenant)

    _, before_metrics = evaluate_report_metrics(report)
    n_src = len(excluded_sources)
    n_sp = len(excluded_spans)
    report.excluded_source_ids_json = "[]"
    report.excluded_span_ids_json = "[]"

    after_cfg, after_metrics = evaluate_report_metrics(report)
    _sync_report_metrics(report, after_metrics)

    log = ReportAuditLog(
        report_id=report.id,
        actor_user_id=user.user_id,
        actor_name=user.full_name,
        action_type="RESTORE_ALL",
        source_id="all-exclusions",
        source_title=f"Pulihkan Semua ({n_src} sumber, {n_sp} blok)",
        reason="Seluruh sumber dan blok yang dikecualikan dipulihkan sekaligus.",
        score_before=before_metrics.similarity_index_pct,
        score_after=after_metrics.similarity_index_pct,
    )
    session.add(log)
    report.audit_logs.append(log)
    await session.commit()
    return serialize_full_report(
        report, tenant=tenant, precomputed=(after_cfg, after_metrics)
    )


__all__ = [
    "apply_filter_update",
    "build_filter_config",
    "evaluate_report_metrics",
    "evaluate_unfiltered_similarity",
    "exclude_source_with_audit",
    "exclude_span_with_audit",
    "render_turnitin_ai_writing_report_pdf",
    "render_turnitin_current_view_pdf",
    "render_turnitin_digital_receipt_pdf",
    "restore_all_exclusions",
    "restore_excluded_source",
    "restore_excluded_span",
    "serialize_full_report",
    "serialize_tca_similarity_report",
]
