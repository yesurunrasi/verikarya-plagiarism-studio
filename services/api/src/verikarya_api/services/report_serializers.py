"""Pure report metric evaluators, DTO serializers, TCA v1 & PDF render builders."""

from __future__ import annotations

import json

from ai_detector import AiDetectionResult, AiHighlightSpan
from citation_auditor import (
    audit_citation_consistency,
    extract_citations_from_text,
)
from similarity_core import (
    DocumentZone,
    FilterConfig,
    ForensicFlag,
    RankedSourceSummary,
    RawMatchSpan,
    TurnitinMetrics,
    compute_turnitin_metrics,
)
from turnitin_pdf import (
    DigitalReceiptPdfInput,
    TurnitinAiReportPdfInput,
    TurnitinReportPdfInput,
    generate_digital_receipt_pdf,
    generate_turnitin_ai_report_pdf,
    generate_turnitin_report_pdf,
)

from ..core.config import settings
from ..infrastructure.models import MatchedSpanRow, SimilarityReport, Submission, Tenant
from ..schemas.api_schemas import (
    ActiveSpanDTO,
    AiSpanDTO,
    AiWritingSummaryDTO,
    AuditLogDTO,
    CitationAuditDTO,
    CitationConsistencyDTO,
    DocumentSectionDTO,
    ForensicFlagDTO,
    FullReportResponse,
    MatchGroupDTO,
    RankedSourceDTO,
    ReportFiltersDTO,
    TcaSimilarityReportResponse,
    TcaTopMatchDTO,
)


def rows_to_domain_spans(rows: list[MatchedSpanRow]) -> list[RawMatchSpan]:
    return [
        RawMatchSpan(
            span_id=r.span_id,
            corpus_id=r.corpus_id,
            source_title=r.source_title,
            source_domain=r.source_domain,
            source_category=r.source_category,  # type: ignore[arg-type]
            source_url=r.source_url,
            match_layer=r.match_layer,  # type: ignore[arg-type]
            match_group=r.match_group,  # type: ignore[arg-type]
            doc_char_start=r.doc_char_start,
            doc_char_end=r.doc_char_end,
            doc_token_start=r.doc_token_start,
            doc_token_end=r.doc_token_end,
            word_count=r.word_count,
            similarity_ratio=r.similarity_ratio,
            matched_text=r.matched_text,
            source_excerpt=r.source_excerpt,
            is_quote=r.is_quote,
            is_bibliography=r.is_bibliography,
            is_short_ref=r.is_short_ref,
            is_abstract=bool(getattr(r, "is_abstract", False)),
        )
        for r in rows
    ]


def build_filter_config(report: SimilarityReport) -> FilterConfig:
    excluded_sources = json.loads(report.excluded_source_ids_json or "[]")
    excluded_spans = json.loads(
        getattr(report, "excluded_span_ids_json", "[]") or "[]"
    )
    return FilterConfig(
        exclude_quotes=report.exclude_quotes,
        exclude_bibliography=report.exclude_bibliography,
        exclude_citations=report.exclude_citations,
        exclude_abstract=bool(getattr(report, "exclude_abstract", False)),
        exclude_small_match_words=report.exclude_small_match_words,
        exclude_small_match_pct=int(
            getattr(report, "exclude_small_match_pct", 0) or 0
        ),
        excluded_source_ids=frozenset(excluded_sources),
        excluded_span_ids=frozenset(excluded_spans),
    )


def _rows_to_domain_zones(sub: Submission) -> list[DocumentZone]:
    raw_zones = getattr(sub, "zones", None) or []
    allowed = {"ABSTRACT", "BODY", "INLINE_QUOTE", "INLINE_CITATION", "BIBLIOGRAPHY"}
    return [
        DocumentZone(
            zone_type=z.zone_type,
            char_start=z.char_start,
            char_end=z.char_end,
            token_start=z.token_start,
            token_end=z.token_end,
        )
        for z in raw_zones
        if z.zone_type in allowed
    ]


def evaluate_report_metrics(
    report: SimilarityReport,
) -> tuple[FilterConfig, TurnitinMetrics]:
    cfg = build_filter_config(report)
    domain_spans = rows_to_domain_spans(report.spans)
    scoring_ver = int(getattr(report, "scoring_version", 1) or 1)
    zones = _rows_to_domain_zones(report.submission) if scoring_ver >= 2 else None
    metrics = compute_turnitin_metrics(
        report.submission.word_count,
        domain_spans,
        cfg,
        zones=zones,
        scoring_version=scoring_ver,
    )
    return (cfg, metrics)


def evaluate_unfiltered_similarity(report: SimilarityReport) -> int:
    """Compute raw unfiltered baseline similarity index for QR verification."""
    domain_spans = rows_to_domain_spans(report.spans)
    baseline = compute_turnitin_metrics(
        report.submission.word_count, domain_spans, FilterConfig()
    )
    return baseline.similarity_index_pct


def _source_to_dto(s: RankedSourceSummary) -> RankedSourceDTO:
    return RankedSourceDTO(
        rank=s.rank,
        color_index=s.color_index,
        corpus_id=s.corpus_id,
        title=s.title,
        domain=s.domain,
        source_category=s.source_category,
        source_url=s.source_url,
        match_layer=s.match_layer,
        matched_words=s.matched_words,
        similarity_pct=s.similarity_pct,
        exact_pct=s.exact_pct,
        match_count=s.match_count,
        sample_excerpt=s.sample_excerpt,
        overlapping_sources=list(s.overlapping_sources),
        full_matched_words=s.full_matched_words,
        full_similarity_pct=s.full_similarity_pct,
        is_primary=s.is_primary,
    )


def _resolve_citation_consistency(sub: Submission) -> CitationConsistencyDTO:
    """Read persisted consistency cache when present, else compute lazily."""
    raw_cache = getattr(sub, "citation_consistency_json", "") or ""
    if raw_cache.strip():
        try:
            cached = json.loads(raw_cache)
            if isinstance(cached, dict) and "bibliography_entries_found" in cached:
                return CitationConsistencyDTO(
                    in_text_citations_found=int(
                        cached.get("in_text_citations_found", 0)
                    ),
                    bibliography_entries_found=int(
                        cached.get("bibliography_entries_found", 0)
                    ),
                    missing_in_bibliography=list(
                        cached.get("missing_in_bibliography", [])
                    ),
                    uncited_in_body=list(cached.get("uncited_in_body", [])),
                )
        except (ValueError, TypeError):
            pass

    extracted_cites = extract_citations_from_text(sub.extracted_text)
    consistency = audit_citation_consistency(sub.extracted_text, extracted_cites)
    return CitationConsistencyDTO(
        in_text_citations_found=consistency.in_text_citations_found,
        bibliography_entries_found=consistency.bibliography_entries_found,
        missing_in_bibliography=list(consistency.missing_in_bibliography),
        uncited_in_body=list(consistency.uncited_in_body),
    )


def _resolve_ai_detection_dto(report: SimilarityReport) -> AiWritingSummaryDTO:
    """Deserialize persisted Turnitin-calibrated AI writing analysis safely."""
    raw_json = getattr(report, "ai_analysis_json", "") or "{}"
    parsed: dict[str, object] = {}
    try:
        loaded = json.loads(raw_json)
        if isinstance(loaded, dict):
            parsed = loaded
    except (ValueError, TypeError):
        parsed = {}

    raw_spans = parsed.get("spans")
    span_dtos: list[AiSpanDTO] = []
    if isinstance(raw_spans, list):
        for item in raw_spans:
            if not isinstance(item, dict):
                continue
            span_dtos.append(
                AiSpanDTO(
                    span_id=str(item.get("span_id", "")),
                    char_start=int(item.get("char_start", 0)),
                    char_end=int(item.get("char_end", 0)),
                    word_count=int(item.get("word_count", 0)),
                    probability=float(item.get("probability", 0.0)),
                    label=str(item.get("label", "ai_generated")),
                    excerpt=str(item.get("excerpt", "")),
                )
            )

    ai_status = str(getattr(report, "ai_status", "UNAVAILABLE") or "UNAVAILABLE")
    # Turnitin 1-19% asterisk rule: never surface highlights when masked
    if ai_status != "DETECTED":
        span_dtos = []

    raw_qual = parsed.get("qualifying_word_count", 0)
    raw_aiw = parsed.get("ai_word_count", 0)
    qual_words = int(raw_qual) if isinstance(raw_qual, (int, float)) else 0
    ai_words = int(raw_aiw) if isinstance(raw_aiw, (int, float)) else 0
    return AiWritingSummaryDTO(
        ai_score_pct=getattr(report, "ai_score_pct", None),
        raw_ai_score_pct=int(getattr(report, "ai_raw_score_pct", 0) or 0),
        status=ai_status,
        display_label=str(getattr(report, "ai_display_label", "N/A") or "N/A"),
        qualifying_word_count=qual_words,
        ai_word_count=ai_words,
        detected_language=str(parsed.get("detected_language", "unknown")),
        provider=str(
            getattr(report, "ai_provider", "verikarya-stylometric-v2")
            or "verikarya-stylometric-v2"
        ),
        calibration_note=str(parsed.get("calibration_note", "")),
        spans=span_dtos,
    )


def serialize_full_report(
    report: SimilarityReport,
    *,
    tenant: Tenant | None = None,
    precomputed: tuple[FilterConfig, TurnitinMetrics] | None = None,
) -> FullReportResponse:
    cfg, metrics = (
        precomputed
        if precomputed is not None
        else evaluate_report_metrics(report)
    )
    sub = report.submission
    rank_lookup = {
        s.corpus_id: (s.rank, s.color_index) for s in metrics.ranked_sources
    }

    active_span_dtos = [
        ActiveSpanDTO(
            span_id=sp.span_id,
            corpus_id=sp.corpus_id,
            rank=rank_lookup[sp.corpus_id][0],
            color_index=rank_lookup[sp.corpus_id][1],
            source_title=sp.source_title,
            source_domain=sp.source_domain,
            source_category=sp.source_category,
            match_layer=sp.match_layer,
            match_group=sp.match_group,
            doc_char_start=sp.doc_char_start,
            doc_char_end=sp.doc_char_end,
            word_count=sp.word_count,
            similarity_ratio=sp.similarity_ratio,
            matched_text=sp.matched_text,
            source_excerpt=sp.source_excerpt,
            is_quote=sp.is_quote,
            is_bibliography=sp.is_bibliography,
            is_abstract=sp.is_abstract,
        )
        for sp in metrics.active_spans
        if sp.corpus_id in rank_lookup
    ]

    ranked_dtos = [_source_to_dto(s) for s in metrics.ranked_sources]
    all_dtos = [_source_to_dto(s) for s in metrics.all_sources]
    mg_dtos: dict[str, MatchGroupDTO] = {
        str(gid): MatchGroupDTO(
            group_id=stat.group_id,
            matched_words=stat.matched_words,
            similarity_pct=stat.similarity_pct,
            block_count=stat.block_count,
        )
        for gid, stat in metrics.match_groups.items()
    }

    flags_raw = json.loads(sub.forensic_flags_json or "[]")
    sections_raw = json.loads(sub.sections_json or "[]")
    warnings_raw = json.loads(report.degraded_warnings_json or "[]")

    audit_dtos = [
        AuditLogDTO(
            id=log.id,
            actor_name=log.actor_name,
            action_type=log.action_type,
            source_id=log.source_id,
            source_title=log.source_title,
            reason=log.reason,
            score_before=log.score_before,
            score_after=log.score_after,
            created_at=log.created_at,
        )
        for log in sorted(report.audit_logs, key=lambda x: x.id, reverse=True)
    ]

    citation_dtos = [
        CitationAuditDTO(
            id=c.id,
            raw_reference=c.raw_reference,
            doi=c.doi,
            status=c.status,
            status_label=c.status_label,
            evidence=c.evidence,
        )
        for c in sub.citations
    ]
    consistency_dto = _resolve_citation_consistency(sub)

    threshold_pct = (
        float(tenant.default_similarity_threshold) if tenant is not None else 20.0
    )
    max_words_cap = (
        int(tenant.max_exclude_small_match_words) if tenant is not None else 40
    )

    return FullReportResponse(
        report_id=report.id,
        submission_id=sub.id,
        numeric_submission_id=sub.numeric_submission_id,
        receipt_code=report.receipt_code,
        title=sub.title,
        author_name=sub.author_name,
        faculty=sub.faculty,
        original_filename=sub.original_filename,
        file_size_bytes=sub.file_size_bytes,
        sha256_hash=sub.sha256_hash,
        deposit_policy=sub.deposit_policy,
        word_count=sub.word_count,
        char_count=sub.char_count,
        page_count=sub.page_count,
        created_at=sub.created_at,
        similarity_index_pct=metrics.similarity_index_pct,
        internet_sources_pct=metrics.internet_sources_pct,
        publications_pct=metrics.publications_pct,
        student_papers_pct=metrics.student_papers_pct,
        matched_words=metrics.matched_words,
        top_source_largest_matched_words=(
            metrics.top_source_largest_matched_words
        ),
        tenant_threshold_pct=threshold_pct,
        max_exclude_small_match_words=max_words_cap,
        filters=ReportFiltersDTO(
            exclude_quotes=cfg.exclude_quotes,
            exclude_bibliography=cfg.exclude_bibliography,
            exclude_citations=cfg.exclude_citations,
            exclude_abstract=cfg.exclude_abstract,
            exclude_small_match_words=cfg.exclude_small_match_words,
            exclude_small_match_pct=cfg.exclude_small_match_pct,
        ),
        excluded_source_ids=sorted(cfg.excluded_source_ids),
        excluded_span_ids=sorted(cfg.excluded_span_ids),
        degraded_warnings=warnings_raw,
        forensic_flags=[ForensicFlagDTO(**f) for f in flags_raw],
        sections=[DocumentSectionDTO(**sec) for sec in sections_raw],
        active_spans=active_span_dtos,
        ranked_sources=ranked_dtos,
        all_sources=all_dtos,
        match_groups=mg_dtos,
        audit_logs=audit_dtos,
        citations=citation_dtos,
        citation_consistency=consistency_dto,
        ai_detection=_resolve_ai_detection_dto(report),
        scoring_version=int(getattr(report, "scoring_version", 2) or 2),
        tca_submission_id=getattr(report, "tca_submission_id", None),
        tca_status=getattr(report, "tca_status", None),
    )


def serialize_tca_similarity_report(
    report: SimilarityReport,
) -> TcaSimilarityReportResponse:
    """Serialize report into Turnitin Core API (TCA v1) JSON contract."""
    _, metrics = evaluate_report_metrics(report)
    type_map = {
        "INTERNET": "INTERNET",
        "PUBLICATION": "PUBLICATION",
        "STUDENT_PAPER": "SUBMITTED_WORK",
    }
    matches = [
        TcaTopMatchDTO(
            source_id=s.corpus_id,
            name=s.title,
            domain=s.domain,
            source_type=type_map.get(s.source_category, "PUBLICATION"),
            matched_word_count_total=s.full_matched_words or s.matched_words,
            percentage=s.similarity_pct,
            url=s.source_url,
        )
        for s in metrics.ranked_sources
    ]
    return TcaSimilarityReportResponse(
        submission_id=report.submission_id,
        status="COMPLETE",
        overall_match_percentage=metrics.similarity_index_pct,
        internet_match_percentage=metrics.internet_sources_pct,
        publication_match_percentage=metrics.publications_pct,
        submitted_works_match_percentage=metrics.student_papers_pct,
        top_source_largest_matched_word_count=(
            metrics.top_source_largest_matched_words
        ),
        time_generated=report.updated_at,
        top_matches=matches,
    )


def render_turnitin_current_view_pdf(
    report: SimilarityReport, *, original_pdf_bytes: bytes | None = None
) -> bytes:
    cfg, metrics = evaluate_report_metrics(report)
    sub = report.submission
    flags_raw = json.loads(sub.forensic_flags_json or "[]")
    flags = tuple(ForensicFlag(**f) for f in flags_raw)
    verify_url = (
        f"{settings.public_web_url.rstrip('/')}/verify/{report.receipt_code}"
    )

    return generate_turnitin_report_pdf(
        TurnitinReportPdfInput(
            numeric_submission_id=sub.numeric_submission_id,
            receipt_code=report.receipt_code,
            title=sub.title,
            author_name=sub.author_name,
            faculty=sub.faculty,
            original_filename=sub.original_filename,
            file_size_bytes=sub.file_size_bytes,
            page_count=sub.page_count,
            word_count=sub.word_count,
            char_count=sub.char_count,
            sha256_hash=sub.sha256_hash,
            submitted_at=sub.created_at,
            raw_text=sub.extracted_text,
            metrics=metrics,
            filters=cfg,
            forensic_flags=flags,
            verify_url=verify_url,
            original_pdf_bytes=original_pdf_bytes,
            deposit_policy=sub.deposit_policy,
            ai_display_label=str(
                getattr(report, "ai_display_label", "N/A") or "N/A"
            ),
            ai_status=str(
                getattr(report, "ai_status", "UNAVAILABLE") or "UNAVAILABLE"
            ),
            ai_provider=str(
                getattr(report, "ai_provider", "verikarya-stylometric-v1")
                or "verikarya-stylometric-v1"
            ),
        )
    )


def render_turnitin_ai_writing_report_pdf(
    report: SimilarityReport, *, original_pdf_bytes: bytes | None = None
) -> bytes:
    """Render 1:1 Turnitin Aug 2026 AI Writing Report PDF (Mode B / Mode A)."""
    sub = report.submission
    ai_dto = _resolve_ai_detection_dto(report)
    raw_parsed: dict[str, object] = {}
    try:
        loaded = json.loads(getattr(report, "ai_analysis_json", "") or "{}")
        if isinstance(loaded, dict):
            raw_parsed = loaded
    except (ValueError, TypeError):
        raw_parsed = {}

    lang_val = (
        ai_dto.detected_language
        if ai_dto.detected_language in ("id", "en", "mixed", "other")
        else "other"
    )
    status_val = (
        ai_dto.status
        if ai_dto.status
        in ("CLEAN", "LOW_CONFIDENCE_MASKED", "DETECTED", "UNAVAILABLE")
        else "UNAVAILABLE"
    )
    span_objs = tuple(
        AiHighlightSpan(
            span_id=sp.span_id,
            char_start=sp.char_start,
            char_end=sp.char_end,
            word_count=sp.word_count,
            probability=sp.probability,
            category=(
                "AI_PARAPHRASED"
                if sp.label == "AI_PARAPHRASED"
                else "AI_GENERATED"
            ),
            text_excerpt=sp.excerpt,
        )
        for sp in ai_dto.spans
    )
    raw_gen = raw_parsed.get("ai_generated_pct", ai_dto.raw_ai_score_pct)
    raw_para = raw_parsed.get("ai_paraphrased_pct", 0)
    ai_domain = AiDetectionResult(
        status=status_val,  # type: ignore[arg-type]
        overall_ai_pct=ai_dto.ai_score_pct,
        raw_ai_pct=ai_dto.raw_ai_score_pct,
        display_label=ai_dto.display_label,
        ai_generated_pct=int(raw_gen) if isinstance(raw_gen, (int, float)) else 0,
        ai_paraphrased_pct=(
            int(raw_para) if isinstance(raw_para, (int, float)) else 0
        ),
        qualifying_word_count=ai_dto.qualifying_word_count,
        total_word_count=sub.word_count,
        language=lang_val,  # type: ignore[arg-type]
        provider=ai_dto.provider,
        caveat_note=ai_dto.calibration_note,
        highlighted_spans=span_objs,
    )
    verify_url = (
        f"{settings.public_web_url.rstrip('/')}/verify/{report.receipt_code}"
    )
    return generate_turnitin_ai_report_pdf(
        TurnitinAiReportPdfInput(
            numeric_submission_id=sub.numeric_submission_id,
            receipt_code=report.receipt_code,
            title=sub.title,
            author_name=sub.author_name,
            faculty=sub.faculty,
            original_filename=sub.original_filename,
            file_size_bytes=sub.file_size_bytes,
            word_count=sub.word_count,
            char_count=sub.char_count,
            sha256_hash=sub.sha256_hash,
            submitted_at=sub.created_at,
            raw_text=sub.extracted_text,
            ai_result=ai_domain,
            verify_url=verify_url,
            page_count=sub.page_count,
            original_pdf_bytes=original_pdf_bytes,
        )
    )


def render_turnitin_digital_receipt_pdf(report: SimilarityReport) -> bytes:
    cfg, metrics = evaluate_report_metrics(report)
    unfiltered_pct = evaluate_unfiltered_similarity(report)
    sub = report.submission
    verify_url = (
        f"{settings.public_web_url.rstrip('/')}/verify/{report.receipt_code}"
    )
    return generate_digital_receipt_pdf(
        DigitalReceiptPdfInput(
            numeric_submission_id=sub.numeric_submission_id,
            receipt_code=report.receipt_code,
            author_name=sub.author_name,
            title=sub.title,
            faculty=sub.faculty,
            original_filename=sub.original_filename,
            file_size_bytes=sub.file_size_bytes,
            page_count=sub.page_count,
            word_count=sub.word_count,
            char_count=sub.char_count,
            similarity_index_pct=metrics.similarity_index_pct,
            unfiltered_similarity_pct=unfiltered_pct,
            excluded_source_count=len(cfg.excluded_source_ids),
            deposit_policy=sub.deposit_policy,
            sha256_hash=sub.sha256_hash,
            submitted_at=sub.created_at,
            verify_url=verify_url,
        )
    )
