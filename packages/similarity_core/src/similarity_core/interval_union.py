"""Pure O(M log M) Interval-Union Scorer with 1:1 Turnitin Index semantics."""

from __future__ import annotations

from .models import (
    DocumentZone,
    FilterConfig,
    MatchGroupStat,
    MatchGroupType,
    MatchLayer,
    RankedSourceSummary,
    RawMatchSpan,
    SourceCategory,
    TurnitinMetrics,
)

# Turnitin Best-Match tie-breaking priority: 1. Internet, 2. Pubs, 3. Student
CATEGORY_PRIORITY: dict[SourceCategory, int] = {
    "INTERNET": 0,
    "PUBLICATION": 1,
    "STUDENT_PAPER": 2,
}


def merge_token_intervals(
    intervals: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Merge half-open token intervals [start, end) in O(M log M)."""
    valid = [(s, e) for s, e in intervals if e > s]
    if not valid:
        return []
    valid.sort(key=lambda x: (x[0], x[1]))
    merged: list[tuple[int, int]] = [valid[0]]
    for start, end in valid[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def union_word_count(intervals: list[tuple[int, int]]) -> int:
    """Total unique matched tokens covered by merged intervals."""
    return sum(end - start for start, end in merge_token_intervals(intervals))


def _intervals_intersection_len(
    a: list[tuple[int, int]], b: list[tuple[int, int]]
) -> int:
    """Two-pointer O(|a| + |b|) intersection length of disjoint interval lists."""
    i = j = total = 0
    while i < len(a) and j < len(b):
        lo = max(a[i][0], b[j][0])
        hi = min(a[i][1], b[j][1])
        if hi > lo:
            total += hi - lo
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return total


def _intervals_difference(
    a: list[tuple[int, int]], b: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Two-pointer O(|a| + |b|) interval difference a \\ b."""
    if not a or not b:
        return list(a)
    out: list[tuple[int, int]] = []
    j = 0
    for start, end in a:
        cur = start
        while j < len(b) and b[j][1] <= cur:
            j += 1
        k = j
        while k < len(b) and b[k][0] < end:
            if b[k][0] > cur:
                out.append((cur, b[k][0]))
            cur = max(cur, b[k][1])
            if cur >= end:
                break
            k += 1
        if cur < end:
            out.append((cur, end))
    return out


def _pct(matched: int, total: int) -> int:
    if total <= 0 or matched <= 0:
        return 0
    return min(100, max(1, round((matched / total) * 100)))


def _best_layer(spans: list[RawMatchSpan]) -> MatchLayer:
    if any(s.match_layer == "L0_EXACT" for s in spans):
        return "L0_EXACT"
    if any(s.match_layer == "L1_NEAR_VERBATIM" for s in spans):
        return "L1_NEAR_VERBATIM"
    if any(s.match_layer == "L3_CROSS_LINGUAL" for s in spans):
        return "L3_CROSS_LINGUAL"
    return "L2_PARAPHRASE"


def _compute_eligible_denominator(
    total_words: int,
    zones: list[DocumentZone] | None,
    filters: FilterConfig,
    scoring_version: int,
) -> int:
    """Compute Turnitin-exact |T_eligible| denominator for scoring_version >= 2."""
    if total_words <= 0:
        return 0
    if scoring_version < 2 or not zones:
        return total_words
    excluded_types: set[str] = set()
    if filters.exclude_quotes:
        excluded_types.add("INLINE_QUOTE")
    if filters.exclude_bibliography:
        excluded_types.add("BIBLIOGRAPHY")
    if filters.exclude_citations:
        excluded_types.add("INLINE_CITATION")
    if filters.exclude_abstract:
        excluded_types.add("ABSTRACT")
    if not excluded_types:
        return total_words

    excluded_ivs = [
        (max(0, z.token_start), min(total_words, z.token_end))
        for z in zones
        if z.zone_type in excluded_types and z.token_end > z.token_start
    ]
    excluded_count = union_word_count(excluded_ivs)
    return max(1, total_words - excluded_count)


def compute_turnitin_metrics(
    total_words: int,
    all_spans: list[RawMatchSpan],
    filters: FilterConfig,
    *,
    zones: list[DocumentZone] | None = None,
    scoring_version: int = 1,
) -> TurnitinMetrics:
    """Compute real-time Turnitin 1:1 metrics via O(M log M) interval ops."""
    denom_words = _compute_eligible_denominator(
        total_words, zones, filters, scoring_version
    )
    filtered: list[RawMatchSpan] = []
    for sp in all_spans:
        if sp.corpus_id in filters.excluded_source_ids:
            continue
        if sp.span_id in filters.excluded_span_ids:
            continue
        if filters.exclude_quotes and sp.is_quote:
            continue
        if filters.exclude_bibliography and sp.is_bibliography:
            continue
        if filters.exclude_citations and sp.is_short_ref:
            continue
        if filters.exclude_abstract and sp.is_abstract:
            continue
        if (
            filters.exclude_small_match_words > 0
            and sp.word_count < filters.exclude_small_match_words
        ):
            continue
        filtered.append(sp)

    # Pre-group spans by source and apply Turnitin percentage threshold if set
    spans_by_source: dict[str, list[RawMatchSpan]] = {}
    for sp in filtered:
        spans_by_source.setdefault(sp.corpus_id, []).append(sp)

    merged_by_source: dict[str, list[tuple[int, int]]] = {
        cid: merge_token_intervals(
            [(s.doc_token_start, s.doc_token_end) for s in s_list]
        )
        for cid, s_list in spans_by_source.items()
    }

    if filters.exclude_small_match_pct > 0 and denom_words > 0:
        keep_ids: set[str] = set()
        for cid, m_intervals in merged_by_source.items():
            full_w = sum(e - s for s, e in m_intervals)
            if (full_w / denom_words) * 100.0 >= filters.exclude_small_match_pct:
                keep_ids.add(cid)
        if len(keep_ids) < len(spans_by_source):
            filtered = [sp for sp in filtered if sp.corpus_id in keep_ids]
            spans_by_source = {
                cid: s_list
                for cid, s_list in spans_by_source.items()
                if cid in keep_ids
            }
            merged_by_source = {
                cid: m_list
                for cid, m_list in merged_by_source.items()
                if cid in keep_ids
            }

    # 1. Exact Interval-Union overall similarity (strictly 0 <= S <= 100)
    overall_matched = min(
        denom_words,
        union_word_count(
            [(sp.doc_token_start, sp.doc_token_end) for sp in filtered]
        ),
    )
    similarity_index_pct = _pct(overall_matched, denom_words)

    # 2. Exact independent Turnitin category indices
    internet_words = union_word_count(
        [
            (sp.doc_token_start, sp.doc_token_end)
            for sp in filtered
            if sp.source_category == "INTERNET"
        ]
    )
    pub_words = union_word_count(
        [
            (sp.doc_token_start, sp.doc_token_end)
            for sp in filtered
            if sp.source_category == "PUBLICATION"
        ]
    )
    student_words = union_word_count(
        [
            (sp.doc_token_start, sp.doc_token_end)
            for sp in filtered
            if sp.source_category == "STUDENT_PAPER"
        ]
    )

    source_raw_order = sorted(
        spans_by_source.items(),
        key=lambda kv: (
            -sum(e - s for s, e in merged_by_source[kv[0]]),
            CATEGORY_PRIORITY[kv[1][0].source_category],
            kv[0],
        ),
    )

    # 3. Greedy Best-Match Primary Source + full All Sources retention
    claimed_intervals: list[tuple[int, int]] = []
    primary_span_ids: set[str] = set()
    ranked_sources: list[RankedSourceSummary] = []
    all_sources: list[RankedSourceSummary] = []
    top_source_largest = 0

    for corpus_id, src_spans in source_raw_order:
        src_merged = merged_by_source[corpus_id]
        full_words = sum(e - s for s, e in src_merged)
        full_pct = _pct(full_words, denom_words)
        top_source_largest = max(top_source_largest, full_words)

        unclaimed = _intervals_difference(src_merged, claimed_intervals)
        unclaimed_words = sum(e - s for s, e in unclaimed)
        head = src_spans[0]
        layer = _best_layer(src_spans)

        # Identify overlapping sources via O(|a|+|b|) interval intersection
        overlaps: list[str] = []
        for other_id, other_spans in source_raw_order:
            if other_id == corpus_id:
                continue
            shared = _intervals_intersection_len(
                src_merged, merged_by_source[other_id]
            )
            if shared >= 4:
                o_pct = _pct(shared, denom_words)
                dom = other_spans[0].source_domain
                overlaps.append(f"{dom} ({o_pct}% tumpang-tindih)")
                if len(overlaps) >= 3:
                    break

        if unclaimed_words > 0:
            contributing_count = 0
            for sp in src_spans:
                span_iv = [(sp.doc_token_start, sp.doc_token_end)]
                if _intervals_intersection_len(span_iv, unclaimed) > 0:
                    primary_span_ids.add(sp.span_id)
                    contributing_count += 1

            claimed_intervals = merge_token_intervals(
                claimed_intervals + unclaimed
            )
            rank = len(ranked_sources) + 1
            exact_pct = (
                round((unclaimed_words / denom_words) * 100.0, 2)
                if denom_words > 0
                else 0.0
            )
            summary = RankedSourceSummary(
                rank=rank,
                color_index=((rank - 1) % 5) + 1,
                corpus_id=corpus_id,
                title=head.source_title,
                domain=head.source_domain,
                source_category=head.source_category,
                source_url=head.source_url,
                match_layer=layer,
                matched_words=unclaimed_words,
                similarity_pct=_pct(unclaimed_words, denom_words),
                exact_pct=exact_pct,
                match_count=contributing_count,
                sample_excerpt=head.source_excerpt,
                overlapping_sources=tuple(overlaps),
                full_matched_words=full_words,
                full_similarity_pct=full_pct,
                is_primary=True,
            )
            ranked_sources.append(summary)
        else:
            # 100%-overlapped secondary source retained for Turnitin All Sources view
            full_exact = (
                round((full_words / denom_words) * 100.0, 2)
                if denom_words > 0
                else 0.0
            )
            all_sources.append(
                RankedSourceSummary(
                    rank=0,
                    color_index=1,
                    corpus_id=corpus_id,
                    title=head.source_title,
                    domain=head.source_domain,
                    source_category=head.source_category,
                    source_url=head.source_url,
                    match_layer=layer,
                    matched_words=0,
                    similarity_pct=0,
                    exact_pct=full_exact,
                    match_count=len(src_spans),
                    sample_excerpt=head.source_excerpt,
                    overlapping_sources=tuple(overlaps),
                    full_matched_words=full_words,
                    full_similarity_pct=full_pct,
                    is_primary=False,
                )
            )

    # Re-sort primary sources strictly by post-subtraction unclaimed words and assign
    # monotonic unique ranks 1..P for primaries and (P+1)..N for overlapped secondaries.
    ranked_sources.sort(
        key=lambda s: (
            -s.matched_words,
            CATEGORY_PRIORITY[s.source_category],
            s.corpus_id,
        )
    )
    reindexed_primary: list[RankedSourceSummary] = []
    for idx, src in enumerate(ranked_sources, start=1):
        reindexed_primary.append(
            RankedSourceSummary(
                rank=idx,
                color_index=((idx - 1) % 5) + 1,
                corpus_id=src.corpus_id,
                title=src.title,
                domain=src.domain,
                source_category=src.source_category,
                source_url=src.source_url,
                match_layer=src.match_layer,
                matched_words=src.matched_words,
                similarity_pct=src.similarity_pct,
                exact_pct=src.exact_pct,
                match_count=src.match_count,
                sample_excerpt=src.sample_excerpt,
                overlapping_sources=src.overlapping_sources,
                full_matched_words=src.full_matched_words,
                full_similarity_pct=src.full_similarity_pct,
                is_primary=True,
            )
        )
    ranked_sources = reindexed_primary

    all_sources.sort(
        key=lambda s: (
            -s.full_matched_words,
            CATEGORY_PRIORITY[s.source_category],
            s.corpus_id,
        )
    )
    reindexed_secondary: list[RankedSourceSummary] = []
    base_rank = len(ranked_sources)
    for offset, sec in enumerate(all_sources, start=1):
        u_rank = base_rank + offset
        reindexed_secondary.append(
            RankedSourceSummary(
                rank=u_rank,
                color_index=((u_rank - 1) % 5) + 1,
                corpus_id=sec.corpus_id,
                title=sec.title,
                domain=sec.domain,
                source_category=sec.source_category,
                source_url=sec.source_url,
                match_layer=sec.match_layer,
                matched_words=0,
                similarity_pct=0,
                exact_pct=sec.exact_pct,
                match_count=sec.match_count,
                sample_excerpt=sec.sample_excerpt,
                overlapping_sources=sec.overlapping_sources,
                full_matched_words=sec.full_matched_words,
                full_similarity_pct=sec.full_similarity_pct,
                is_primary=False,
            )
        )
    all_sources = ranked_sources + reindexed_secondary

    # 4. Turnitin Enhanced 4 Match Group Breakdown over primary active spans
    primary_active = [sp for sp in filtered if sp.span_id in primary_span_ids]
    match_groups: dict[MatchGroupType, MatchGroupStat] = {}
    groups: tuple[MatchGroupType, ...] = (
        "not_cited",
        "missing_quotes",
        "missing_citation",
        "cited_quoted",
    )
    for g_id in groups:
        g_spans = [sp for sp in primary_active if sp.match_group == g_id]
        g_words = union_word_count(
            [(sp.doc_token_start, sp.doc_token_end) for sp in g_spans]
        )
        match_groups[g_id] = MatchGroupStat(
            group_id=g_id,
            matched_words=g_words,
            similarity_pct=_pct(g_words, denom_words) if g_words > 0 else 0,
            block_count=len(g_spans),
        )

    return TurnitinMetrics(
        total_words=total_words,
        matched_words=overall_matched,
        similarity_index_pct=similarity_index_pct,
        internet_sources_pct=(
            _pct(internet_words, denom_words) if internet_words > 0 else 0
        ),
        publications_pct=_pct(pub_words, denom_words) if pub_words > 0 else 0,
        student_papers_pct=(
            _pct(student_words, denom_words) if student_words > 0 else 0
        ),
        active_spans=tuple(primary_active),
        ranked_sources=tuple(ranked_sources),
        match_groups=match_groups,
        primary_span_ids=frozenset(primary_span_ids),
        all_sources=tuple(all_sources),
        top_source_largest_matched_words=top_source_largest,
        eligible_words=denom_words,
        scoring_version=scoring_version,
    )
