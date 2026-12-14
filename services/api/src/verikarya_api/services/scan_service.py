"""End-to-end similarity scan & rescan orchestrator connecting packages & DB."""

from __future__ import annotations

import asyncio
import json
import re
import secrets
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import UTC, datetime

from ai_detector import (
    AiDetectionResult,
    AiProviderConfig,
    detect_ai_writing_async,
)
from citation_auditor import (
    ExtractedCitation,
    audit_citation_consistency,
    extract_citations_from_text,
    verify_citations,
)
from similarity_core import (
    CorpusCandidate,
    DocumentZone,
    FilterConfig,
    ForensicFlag,
    RawMatchSpan,
    TurnitinMetrics,
    WordToken,
    align_document_against_corpus,
    compute_turnitin_metrics,
    compute_winnowing_hashes,
    detect_document_zones,
    detect_forensic_flags,
    extract_sections,
    plan_adaptive_queries,
    tokenize_document,
)
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.security import AuthenticatedUser
from ..infrastructure.corpus_clients import fetch_live_tricorpus_candidates
from ..infrastructure.database import apply_rls_tenant_context
from ..infrastructure.models import (
    CitationAuditRow,
    DocumentZoneRow,
    MatchedSpanRow,
    ReportAuditLog,
    SimilarityReport,
    Submission,
)
from ..infrastructure.storage import SubmissionFileStore
from ..repositories.corpus_repo import (
    get_candidates_for_tenant,
    index_corpus_document,
)
from .provider_config_service import (
    ResolvedTenantProviderKeys,
    resolve_tenant_provider_keys,
)


def _generate_turnitin_submission_id() -> int:
    """Generate authentic 10-digit numeric Submission ID (e.g. 2695598485)."""
    return 2_000_000_000 + secrets.randbelow(900_000_000)


def _generate_receipt_code() -> str:
    return f"VK-{secrets.token_hex(4).upper()}-{secrets.token_hex(2).upper()}"


def _extract_reference_title_query(raw_ref: str) -> str:
    """Extract clean title phrase from an APA/IEEE reference line."""
    cleaned = re.sub(r"https?://\S+", "", raw_ref).strip()
    year_split = re.split(
        r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)\.?\s*", cleaned, maxsplit=1
    )
    tail = year_split[1] if len(year_split) > 1 else cleaned
    sentence = tail.split(".")[0].strip()
    words = [w for w in re.findall(r"[A-Za-z0-9\-]{3,}", sentence)][:9]
    return " ".join(words)


def _run_stage0_cpu(
    extracted_text: str,
    pdf_forensic_flags: tuple[ForensicFlag, ...] = (),
) -> tuple[
    list[ForensicFlag],
    list[WordToken],
    list[DocumentZone],
    list[dict[str, object]],
    list[ExtractedCitation],
    str,
]:
    """Pure CPU Stage 0 preprocessing offloaded via asyncio.to_thread."""
    forensic_flags = detect_forensic_flags(extracted_text) + list(
        pdf_forensic_flags
    )
    tokens = tokenize_document(extracted_text)
    zones = detect_document_zones(extracted_text, tokens)
    sections = extract_sections(extracted_text)
    extracted_cites = extract_citations_from_text(extracted_text)
    consistency = audit_citation_consistency(extracted_text, extracted_cites)
    consistency_json = json.dumps(
        {
            "in_text_citations_found": consistency.in_text_citations_found,
            "bibliography_entries_found": consistency.bibliography_entries_found,
            "missing_in_bibliography": list(consistency.missing_in_bibliography),
            "uncited_in_body": list(consistency.uncited_in_body),
        },
        ensure_ascii=False,
    )
    return (
        forensic_flags,
        tokens,
        zones,
        sections,
        extracted_cites,
        consistency_json,
    )


def _run_stage23_cpu(
    extracted_text: str,
    tokens: list[WordToken],
    zones: list[DocumentZone],
    all_candidates: list[CorpusCandidate],
    filters: FilterConfig,
    *,
    scoring_version: int = 2,
) -> tuple[list[RawMatchSpan], TurnitinMetrics]:
    """Pure CPU Stage 2-3 alignment & Interval-Union scoring offloaded to thread."""
    raw_spans = align_document_against_corpus(
        raw_text=extracted_text,
        doc_tokens=tokens,
        zones=zones,
        candidates=all_candidates,
        k_seed=4,
        min_match_words=5,
    )
    metrics = compute_turnitin_metrics(
        len(tokens),
        raw_spans,
        filters,
        zones=zones,
        scoring_version=scoring_version,
    )
    return (raw_spans, metrics)


def _build_tricorpus_query_plan(
    title: str,
    extracted_text: str,
    tokens: list[WordToken],
    zones: list[DocumentZone],
    extracted_cites: list[ExtractedCitation],
) -> tuple[list[str], list[str], list[str], set[int]]:
    plan = plan_adaptive_queries(
        extracted_text,
        tokens,
        zones,
        title=title,
        max_web_queries=settings.max_web_queries,
    )
    scholarly = list(plan.scholarly_queries)
    for cite in extracted_cites[:12]:
        ref_q = _extract_reference_title_query(cite.raw_reference)
        if len(ref_q.split()) >= 4:
            scholarly.append(ref_q)
    q_hashes = {h for h, _ in compute_winnowing_hashes(tokens)}
    return (
        scholarly,
        list(plan.wikipedia_queries),
        list(plan.web_queries),
        q_hashes,
    )


StageCallback = Callable[[int, str, str, int], Awaitable[None] | None]


async def _notify_stage(
    cb: StageCallback | None,
    stage_idx: int,
    stage: str,
    label: str,
    progress_pct: int,
) -> None:
    if cb is None:
        return
    res = cb(stage_idx, stage, label, progress_pct)
    if res is not None:
        await res


def _build_ai_config(
    enable_live: bool,
    *,
    provider_keys: ResolvedTenantProviderKeys | None = None,
) -> AiProviderConfig:
    """Build Turnitin-2026-calibrated AI detector config from tenant DB & app settings."""
    pk = provider_keys
    return AiProviderConfig(
        provider=(settings.ai_provider if enable_live else "local"),
        gptzero_api_key=(
            (pk.gptzero_api_key if pk is not None else settings.gptzero_api_key)
            if enable_live
            else ""
        ),
        pangram_api_key=(
            (pk.pangram_api_key if pk is not None else settings.pangram_api_key)
            if enable_live
            else ""
        ),
        originality_api_key=(
            (
                pk.originality_api_key
                if pk is not None
                else settings.originality_api_key
            )
            if enable_live
            else ""
        ),
        sapling_api_key=settings.sapling_api_key if enable_live else "",
        winston_api_key=(
            (pk.winston_api_key if pk is not None else settings.winston_api_key)
            if enable_live
            else ""
        ),
        copyleaks_email=(
            (pk.copyleaks_email if pk is not None else settings.copyleaks_email)
            if enable_live
            else ""
        ),
        copyleaks_api_key=(
            (pk.copyleaks_api_key if pk is not None else settings.copyleaks_api_key)
            if enable_live
            else ""
        ),
    )


def _serialize_ai_analysis(result: AiDetectionResult) -> str:
    ai_word_count = sum(sp.word_count for sp in result.highlighted_spans)
    return json.dumps(
        {
            "ai_generated_pct": result.ai_generated_pct,
            "ai_paraphrased_pct": result.ai_paraphrased_pct,
            "qualifying_word_count": result.qualifying_word_count,
            "total_word_count": result.total_word_count,
            "ai_word_count": ai_word_count,
            "detected_language": result.language,
            "calibration_note": result.caveat_note,
            "signals": result.signals,
            "spans": [
                {
                    "span_id": sp.span_id,
                    "char_start": sp.char_start,
                    "char_end": sp.char_end,
                    "word_count": sp.word_count,
                    "probability": sp.probability,
                    "label": sp.category,
                    "excerpt": sp.text_excerpt,
                }
                for sp in result.highlighted_spans
            ],
        },
        ensure_ascii=False,
    )


async def _run_ai_detection(
    extracted_text: str,
    *,
    enable_live: bool,
    provider_keys: ResolvedTenantProviderKeys | None = None,
) -> tuple[AiDetectionResult, list[str]]:
    if not settings.enable_ai_detection:
        return (
            AiDetectionResult(
                status="UNAVAILABLE",
                overall_ai_pct=None,
                raw_ai_pct=0,
                display_label="N/A",
                ai_generated_pct=0,
                ai_paraphrased_pct=0,
                qualifying_word_count=0,
                total_word_count=len(extracted_text.split()),
                language="other",
                provider="disabled",
                caveat_note="Deteksi AI dinonaktifkan oleh administrator server.",
                highlighted_spans=(),
            ),
            [],
        )
    return await detect_ai_writing_async(
        extracted_text,
        config=_build_ai_config(enable_live, provider_keys=provider_keys),
        enable_live=enable_live,
    )


async def execute_full_scan(
    session: AsyncSession,
    file_store: SubmissionFileStore,
    user: AuthenticatedUser,
    *,
    title: str,
    author_name: str,
    faculty: str,
    original_filename: str,
    mime_type: str,
    raw_bytes: bytes,
    extracted_text: str,
    page_count: int,
    deposit_policy: str,
    pdf_forensic_flags: tuple[ForensicFlag, ...] = (),
    initial_filters: dict[str, object] | None = None,
    enable_live_external: bool | None = None,
    on_stage: StageCallback | None = None,
) -> tuple[Submission, SimilarityReport]:
    """Run 4-stage Multi-Corpus similarity, AI & citation pipeline with short DB write txn."""
    live_flag = (
        settings.enable_live_external_apis
        if enable_live_external is None
        else enable_live_external
    )
    submission_id = str(uuid.uuid4())
    sha256_hash, storage_key = await asyncio.to_thread(
        file_store.save, submission_id, raw_bytes
    )

    try:
        # Stage 0: Anti-Evasion Forensics + Tokenization + Zoning (offloaded, no DB write lock)
        await _notify_stage(
            on_stage, 0, "STAGE_0_FORENSICS", "Forensik Anti-Evasi & Zonasi", 20
        )
        (
            forensic_flags,
            tokens,
            zones,
            sections,
            extracted_cites,
            consistency_json,
        ) = await asyncio.to_thread(
            _run_stage0_cpu, extracted_text, pdf_forensic_flags
        )

        # Stage 1: Tenant-Scoped DB Corpus read + Live Multi-Corpus v5.0 + AI + DOI verification
        # All slow external network I/O completes BEFORE opening any DB write transaction.
        await _notify_stage(
            on_stage,
            1,
            "STAGE_1_RETRIEVAL",
            "Pencarian Multi-Korpus v5.0, Hidrasi OA & Deteksi AI",
            50,
        )
        await apply_rls_tenant_context(session, user.tenant_id)
        scholarly_queries, wiki_queries, web_queries, query_hashes = (
            await asyncio.to_thread(
                _build_tricorpus_query_plan,
                title,
                extracted_text,
                tokens,
                zones,
                extracted_cites,
            )
        )
        tenant_keys = await resolve_tenant_provider_keys(session, user.tenant_id)
        db_candidates = await get_candidates_for_tenant(
            session,
            tenant_id=user.tenant_id,
            exclude_submission_id=submission_id,
            query_hashes=query_hashes,
        )
        cited_dois = [c.doi for c in extracted_cites if c.doi][:12]
        (live_candidates, corpus_warnings), (ai_result, ai_warnings), verified_cites = (
            await asyncio.gather(
                fetch_live_tricorpus_candidates(
                    scholarly_queries,
                    wiki_queries,
                    web_queries=web_queries,
                    cited_dois=cited_dois,
                    enable_live=live_flag,
                    db_session=session,
                    provider_keys=tenant_keys,
                ),
                _run_ai_detection(
                    extracted_text,
                    enable_live=live_flag,
                    provider_keys=tenant_keys,
                ),
                verify_citations(extracted_cites, enable_live_http=live_flag),
            )
        )
        warnings = list(corpus_warnings) + list(ai_warnings)
        all_candidates = db_candidates + live_candidates

        init_f = initial_filters or {}
        raw_sm_w = init_f.get("exclude_small_match_words", 0)
        raw_sm_p = init_f.get("exclude_small_match_pct", 0)
        default_filters = FilterConfig(
            exclude_quotes=bool(init_f.get("exclude_quotes", False)),
            exclude_bibliography=bool(init_f.get("exclude_bibliography", False)),
            exclude_citations=bool(init_f.get("exclude_citations", False)),
            exclude_abstract=bool(init_f.get("exclude_abstract", False)),
            exclude_small_match_words=(
                int(raw_sm_w) if isinstance(raw_sm_w, (int, float, str)) else 0
            ),
            exclude_small_match_pct=(
                int(raw_sm_p) if isinstance(raw_sm_p, (int, float, str)) else 0
            ),
        )
        # Stage 2-3: Align & Compute Turnitin 1:1 Metrics (offloaded, no DB write lock)
        await _notify_stage(
            on_stage,
            2,
            "STAGE_2_ALIGNMENT",
            "Penyelarasan Seed-and-Extend L0-L2",
            78,
        )
        raw_spans, metrics = await asyncio.to_thread(
            _run_stage23_cpu,
            extracted_text,
            tokens,
            zones,
            all_candidates,
            default_filters,
        )
        await _notify_stage(
            on_stage,
            3,
            "STAGE_3_SCORING",
            "Interval-Union, Kalibrasi AI & Persistensi Laporan",
            95,
        )

        # Short atomic DB write phase (<50ms) with collision retry on random IDs
        word_count = len(tokens)
        char_count = len(extracted_text)
        forensic_json = json.dumps(
            [asdict(f) for f in forensic_flags], ensure_ascii=False
        )
        sections_json = json.dumps(sections, ensure_ascii=False)
        warnings_json = json.dumps(warnings, ensure_ascii=False)
        ai_json = _serialize_ai_analysis(ai_result)

        submission: Submission | None = None
        report: SimilarityReport | None = None
        for attempt in range(3):
            await apply_rls_tenant_context(session, user.tenant_id)
            submission = Submission(
                id=submission_id,
                numeric_submission_id=_generate_turnitin_submission_id(),
                tenant_id=user.tenant_id,
                user_id=user.user_id,
                title=title.strip(),
                author_name=(author_name.strip() or user.full_name),
                faculty=faculty.strip() or "Fakultas Ilmu Komputer",
                original_filename=original_filename,
                mime_type=mime_type,
                file_size_bytes=len(raw_bytes),
                sha256_hash=sha256_hash,
                storage_object_key=storage_key,
                deposit_policy=deposit_policy,
                status="COMPLETED",
                word_count=word_count,
                char_count=char_count,
                page_count=page_count,
                extracted_text=extracted_text,
                forensic_flags_json=forensic_json,
                sections_json=sections_json,
                citation_consistency_json=consistency_json,
            )
            report = SimilarityReport(
                id=str(uuid.uuid4()),
                submission_id=submission_id,
                tenant_id=user.tenant_id,
                receipt_code=_generate_receipt_code(),
                scoring_version=2,
                similarity_index_pct=metrics.similarity_index_pct,
                internet_sources_pct=metrics.internet_sources_pct,
                publications_pct=metrics.publications_pct,
                student_papers_pct=metrics.student_papers_pct,
                exclude_quotes=default_filters.exclude_quotes,
                exclude_bibliography=default_filters.exclude_bibliography,
                exclude_citations=default_filters.exclude_citations,
                exclude_abstract=default_filters.exclude_abstract,
                exclude_small_match_words=default_filters.exclude_small_match_words,
                exclude_small_match_pct=default_filters.exclude_small_match_pct,
                excluded_source_ids_json="[]",
                excluded_span_ids_json="[]",
                degraded_warnings_json=warnings_json,
                ai_score_pct=ai_result.overall_ai_pct,
                ai_raw_score_pct=ai_result.raw_ai_pct,
                ai_status=ai_result.status,
                ai_display_label=ai_result.display_label,
                ai_provider=ai_result.provider,
                ai_analysis_json=ai_json,
            )
            session.add(submission)
            session.add(report)
            try:
                await session.flush()
                break
            except IntegrityError:
                await session.rollback()
                if attempt == 2:
                    raise

        assert submission is not None and report is not None

        session.add_all(
            [
                MatchedSpanRow(
                    report_id=report.id,
                    span_id=sp.span_id,
                    corpus_id=sp.corpus_id,
                    source_title=sp.source_title,
                    source_domain=sp.source_domain,
                    source_category=sp.source_category,
                    source_url=sp.source_url,
                    match_layer=sp.match_layer,
                    match_group=sp.match_group,
                    doc_char_start=sp.doc_char_start,
                    doc_char_end=sp.doc_char_end,
                    doc_token_start=sp.doc_token_start,
                    doc_token_end=sp.doc_token_end,
                    word_count=sp.word_count,
                    similarity_ratio=sp.similarity_ratio,
                    matched_text=sp.matched_text,
                    source_excerpt=sp.source_excerpt,
                    is_quote=sp.is_quote,
                    is_bibliography=sp.is_bibliography,
                    is_short_ref=sp.is_short_ref,
                    is_abstract=sp.is_abstract,
                )
                for sp in raw_spans
            ]
        )

        session.add_all(
            [
                DocumentZoneRow(
                    submission_id=submission_id,
                    tenant_id=user.tenant_id,
                    zone_type=z.zone_type,
                    char_start=z.char_start,
                    char_end=z.char_end,
                    token_start=z.token_start,
                    token_end=z.token_end,
                    language_code=ai_result.language,
                )
                for z in zones
            ]
        )

        session.add_all(
            [
                CitationAuditRow(
                    submission_id=submission_id,
                    raw_reference=vc.raw_reference,
                    doi=vc.doi,
                    status=vc.status,
                    status_label=vc.status_label,
                    evidence=vc.evidence,
                )
                for vc in verified_cites
            ]
        )

        if deposit_policy == "INSTITUTION_ONLY":
            await index_corpus_document(
                session,
                tenant_id=user.tenant_id,
                source_category="STUDENT_PAPER",
                title=(
                    f"Submitted to {submission.faculty} "
                    f"({submission.title[:80]})"
                ),
                domain=f"Submitted to {submission.faculty}",
                full_text=extracted_text,
                source_submission_id=submission_id,
            )

        await session.commit()
        return (submission, report)
    except Exception:
        await session.rollback()
        await asyncio.to_thread(file_store.delete, storage_key)
        raise


async def rescan_existing_submission(
    session: AsyncSession,
    report: SimilarityReport,
    user: AuthenticatedUser,
    *,
    enable_live_external: bool | None = None,
) -> SimilarityReport:
    """Turnitin 'New Report' parity: re-scan existing manuscript across v5.0 corpora & AI."""
    await apply_rls_tenant_context(session, user.tenant_id)
    live_flag = (
        settings.enable_live_external_apis
        if enable_live_external is None
        else enable_live_external
    )
    sub = report.submission
    score_before = report.similarity_index_pct
    raw_text = sub.extracted_text
    doc_title = sub.title
    sub_id = sub.id

    existing_flags = json.loads(sub.forensic_flags_json or "[]")
    preserved_pdf_flags = [
        f for f in existing_flags if f.get("flag_type") == "HIDDEN_TEXT"
    ]
    (
        fresh_flag_objs,
        tokens,
        zones,
        sections,
        extracted_cites,
        consistency_json,
    ) = await asyncio.to_thread(_run_stage0_cpu, raw_text)

    scholarly_queries, wiki_queries, web_queries, query_hashes = (
        await asyncio.to_thread(
            _build_tricorpus_query_plan,
            doc_title,
            raw_text,
            tokens,
            zones,
            extracted_cites,
        )
    )
    tenant_keys = await resolve_tenant_provider_keys(session, user.tenant_id)
    db_candidates = await get_candidates_for_tenant(
        session,
        tenant_id=user.tenant_id,
        exclude_submission_id=sub_id,
        query_hashes=query_hashes,
    )
    cited_dois = [c.doi for c in extracted_cites if c.doi][:12]
    # Run all slow network I/O BEFORE mutating ORM rows
    (live_candidates, corpus_warnings), (ai_result, ai_warnings), verified_cites = (
        await asyncio.gather(
            fetch_live_tricorpus_candidates(
                scholarly_queries,
                wiki_queries,
                web_queries=web_queries,
                cited_dois=cited_dois,
                enable_live=live_flag,
                db_session=session,
                provider_keys=tenant_keys,
            ),
            _run_ai_detection(
                raw_text,
                enable_live=live_flag,
                provider_keys=tenant_keys,
            ),
            verify_citations(extracted_cites, enable_live_http=live_flag),
        )
    )
    warnings = list(corpus_warnings) + list(ai_warnings)
    all_candidates = db_candidates + live_candidates

    current_cfg = FilterConfig(
        exclude_quotes=report.exclude_quotes,
        exclude_bibliography=report.exclude_bibliography,
        exclude_citations=report.exclude_citations,
        exclude_abstract=report.exclude_abstract,
        exclude_small_match_words=report.exclude_small_match_words,
        exclude_small_match_pct=report.exclude_small_match_pct,
        excluded_source_ids=frozenset(
            json.loads(report.excluded_source_ids_json or "[]")
        ),
        excluded_span_ids=frozenset(
            json.loads(report.excluded_span_ids_json or "[]")
        ),
    )
    raw_spans, metrics = await asyncio.to_thread(
        _run_stage23_cpu,
        raw_text,
        tokens,
        zones,
        all_candidates,
        current_cfg,
    )

    # Short atomic DB write phase
    await apply_rls_tenant_context(session, user.tenant_id)
    fresh_flags = [asdict(f) for f in fresh_flag_objs]
    sub.forensic_flags_json = json.dumps(
        fresh_flags + preserved_pdf_flags, ensure_ascii=False
    )
    sub.sections_json = json.dumps(sections, ensure_ascii=False)
    sub.citation_consistency_json = consistency_json
    sub.word_count = len(tokens)
    sub.char_count = len(raw_text)

    await session.execute(
        delete(MatchedSpanRow).where(MatchedSpanRow.report_id == report.id)
    )
    session.add_all(
        [
            MatchedSpanRow(
                report_id=report.id,
                span_id=sp.span_id,
                corpus_id=sp.corpus_id,
                source_title=sp.source_title,
                source_domain=sp.source_domain,
                source_category=sp.source_category,
                source_url=sp.source_url,
                match_layer=sp.match_layer,
                match_group=sp.match_group,
                doc_char_start=sp.doc_char_start,
                doc_char_end=sp.doc_char_end,
                doc_token_start=sp.doc_token_start,
                doc_token_end=sp.doc_token_end,
                word_count=sp.word_count,
                similarity_ratio=sp.similarity_ratio,
                matched_text=sp.matched_text,
                source_excerpt=sp.source_excerpt,
                is_quote=sp.is_quote,
                is_bibliography=sp.is_bibliography,
                is_short_ref=sp.is_short_ref,
                is_abstract=sp.is_abstract,
            )
            for sp in raw_spans
        ]
    )

    await session.execute(
        delete(CitationAuditRow).where(CitationAuditRow.submission_id == sub_id)
    )
    session.add_all(
        [
            CitationAuditRow(
                submission_id=sub_id,
                raw_reference=vc.raw_reference,
                doi=vc.doi,
                status=vc.status,
                status_label=vc.status_label,
                evidence=vc.evidence,
            )
            for vc in verified_cites
        ]
    )

    await session.execute(
        delete(DocumentZoneRow).where(DocumentZoneRow.submission_id == sub_id)
    )
    session.add_all(
        [
            DocumentZoneRow(
                submission_id=sub_id,
                tenant_id=user.tenant_id,
                zone_type=z.zone_type,
                char_start=z.char_start,
                char_end=z.char_end,
                token_start=z.token_start,
                token_end=z.token_end,
                language_code=ai_result.language,
            )
            for z in zones
        ]
    )

    report.scoring_version = 2
    report.similarity_index_pct = metrics.similarity_index_pct
    report.internet_sources_pct = metrics.internet_sources_pct
    report.publications_pct = metrics.publications_pct
    report.student_papers_pct = metrics.student_papers_pct
    report.degraded_warnings_json = json.dumps(warnings, ensure_ascii=False)
    report.ai_score_pct = ai_result.overall_ai_pct
    report.ai_raw_score_pct = ai_result.raw_ai_pct
    report.ai_status = ai_result.status
    report.ai_display_label = ai_result.display_label
    report.ai_provider = ai_result.provider
    report.ai_analysis_json = _serialize_ai_analysis(ai_result)
    report.updated_at = datetime.now(UTC)

    audit_log = ReportAuditLog(
        report_id=report.id,
        actor_user_id=user.user_id,
        actor_name=user.full_name,
        action_type="RESCAN_REPORT",
        source_id="tricorpus-v5.0",
        source_title="Multi-Corpus Live Retriever v5.0 + AI Detector",
        reason=(
            f"Pemindaian ulang terhadap {len(all_candidates)} kandidat korpus "
            "(Crossref, DOAJ, OpenAIRE, CORE, Semantic Scholar, DataCite, "
            "Europe PMC, arXiv, OpenAlex, Wikipedia, hidrasi PDF/HTML, & AI)."
        ),
        score_before=score_before,
        score_after=metrics.similarity_index_pct,
    )
    session.add(audit_log)
    await session.commit()
    return report
