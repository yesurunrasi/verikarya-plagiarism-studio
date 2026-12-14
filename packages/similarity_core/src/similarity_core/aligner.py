"""Stage 1-3 seed-and-extend alignment, L0/L1/L2 scoring & Match Group classifier."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable

from rapidfuzz import fuzz

from .language import detect_text_language
from .models import (
    CorpusCandidate,
    DocumentZone,
    MatchGroupType,
    MatchLayer,
    RawMatchSpan,
    WordToken,
)
from .stemming import get_bilingual_stemmer
from .winnowing import STOPWORDS_ID_EN
from .zoning import tokenize_document

SemanticMatcherFn = Callable[
    [list[tuple[int, int, str]], CorpusCandidate],
    list[tuple[int, int, float, str, str]],
]

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


def _overlaps_zone(
    tok_start: int, tok_end: int, zones: list[DocumentZone], ztype: str
) -> bool:
    span_len = max(1, tok_end - tok_start)
    overlap = 0
    for z in zones:
        if z.zone_type != ztype:
            continue
        lo = max(tok_start, z.token_start)
        hi = min(tok_end, z.token_end)
        if hi > lo:
            overlap += hi - lo
    return (overlap / span_len) >= 0.45


def _has_nearby_citation(
    tok_start: int, tok_end: int, zones: list[DocumentZone], margin: int = 8
) -> bool:
    for z in zones:
        if z.zone_type != "INLINE_CITATION":
            continue
        if z.token_start <= tok_end + margin and z.token_end >= tok_start - margin:
            return True
    return False


def classify_match_group(is_quote: bool, has_citation: bool) -> MatchGroupType:
    """Classify into Turnitin Enhanced Similarity Report's 4 official Match Groups."""
    if is_quote and has_citation:
        return "cited_quoted"
    if is_quote and not has_citation:
        return "missing_citation"
    if (not is_quote) and has_citation:
        return "missing_quotes"
    return "not_cited"


def _content_word_set(text_norm: str) -> frozenset[str]:
    return frozenset(
        w for w in text_norm.split() if len(w) >= 4 and w not in STOPWORDS_ID_EN
    )


def align_document_against_corpus(
    raw_text: str,
    doc_tokens: list[WordToken],
    zones: list[DocumentZone],
    candidates: list[CorpusCandidate],
    k_seed: int = 4,
    min_match_words: int = 5,
    *,
    semantic_matcher: SemanticMatcherFn | None = None,
) -> list[RawMatchSpan]:
    """Align submission tokens against corpus via O(T) L0/L1-stemmed + L2/L3."""
    if len(doc_tokens) < min_match_words or not candidates:
        return []

    spans: list[RawMatchSpan] = []
    lang = detect_text_language(raw_text)
    stemmer = get_bilingual_stemmer()

    doc_kgrams: dict[tuple[str, ...], list[int]] = {}
    for i in range(len(doc_tokens) - k_seed + 1):
        key = tuple(doc_tokens[j].normalized for j in range(i, i + k_seed))
        doc_kgrams.setdefault(key, []).append(i)

    doc_stems = stemmer.stem_tokens([t.normalized for t in doc_tokens], lang)
    doc_stem_kgrams: dict[tuple[str, ...], list[int]] = {}
    for i in range(len(doc_stems) - k_seed + 1):
        s_key = tuple(doc_stems[j] for j in range(i, i + k_seed))
        content_hits = sum(
            1 for w in s_key if len(w) >= 4 and w not in STOPWORDS_ID_EN
        )
        if content_hits >= 2:
            doc_stem_kgrams.setdefault(s_key, []).append(i)

    doc_sentences = _extract_sentence_windows(raw_text, doc_tokens)
    doc_sent_triples = [(s, e, txt) for s, e, txt, _ in doc_sentences]

    for cand in candidates:
        cand_tokens = tokenize_document(cand.full_text)
        if len(cand_tokens) < min_match_words:
            continue

        matched_intervals: list[tuple[int, int, int, int, float, MatchLayer]] = []

        # --- Pass A: Seed-and-Extend Lexical Alignment (L0 / L1) ---
        cand_idx = 0
        while cand_idx <= len(cand_tokens) - k_seed:
            key = tuple(
                cand_tokens[j].normalized for j in range(cand_idx, cand_idx + k_seed)
            )
            doc_positions = doc_kgrams.get(key)
            if not doc_positions:
                cand_idx += 1
                continue

            best_ext = 0
            for d_start in doc_positions:
                d_end = d_start + k_seed
                c_end = cand_idx + k_seed
                gaps_used = 0
                while d_end < len(doc_tokens) and c_end < len(cand_tokens):
                    d_norm = doc_tokens[d_end].normalized
                    c_norm = cand_tokens[c_end].normalized
                    if d_norm == c_norm:
                        d_end += 1
                        c_end += 1
                    elif (
                        gaps_used < 2
                        and d_end + 1 < len(doc_tokens)
                        and c_end + 1 < len(cand_tokens)
                        and doc_tokens[d_end + 1].normalized
                        == cand_tokens[c_end + 1].normalized
                    ):
                        gaps_used += 1
                        d_end += 2
                        c_end += 2
                    elif (
                        gaps_used < 2
                        and d_end + 1 < len(doc_tokens)
                        and doc_tokens[d_end + 1].normalized == c_norm
                    ):
                        gaps_used += 1
                        d_end += 2
                        c_end += 1
                    elif (
                        gaps_used < 2
                        and c_end + 1 < len(cand_tokens)
                        and d_norm == cand_tokens[c_end + 1].normalized
                    ):
                        gaps_used += 1
                        d_end += 1
                        c_end += 2
                    else:
                        break

                span_len = d_end - d_start
                if span_len >= k_seed:
                    layer: MatchLayer = (
                        "L0_EXACT" if gaps_used == 0 else "L1_NEAR_VERBATIM"
                    )
                    ratio = (
                        1.0
                        if gaps_used == 0
                        else max(0.82, 1.0 - (gaps_used / span_len))
                    )
                    matched_intervals.append(
                        (d_start, d_end, cand_idx, c_end, ratio, layer)
                    )
                    best_ext = max(best_ext, span_len)

            cand_idx += max(1, best_ext // 2)

        # --- Pass A2: Bilingual Stemmed Seed-and-Extend (L1_NEAR_VERBATIM) ---
        cand_stems = stemmer.stem_tokens([t.normalized for t in cand_tokens], lang)
        s_idx = 0
        while s_idx <= len(cand_stems) - k_seed:
            s_key = tuple(cand_stems[j] for j in range(s_idx, s_idx + k_seed))
            s_positions = doc_stem_kgrams.get(s_key)
            if not s_positions:
                s_idx += 1
                continue

            best_s_ext = 0
            for d_start in s_positions:
                d_end = d_start + k_seed
                c_end = s_idx + k_seed
                gaps_used = 0
                while d_end < len(doc_stems) and c_end < len(cand_stems):
                    ds = doc_stems[d_end]
                    cs = cand_stems[c_end]
                    if ds == cs:
                        d_end += 1
                        c_end += 1
                    elif (
                        gaps_used < 3
                        and d_end + 1 < len(doc_stems)
                        and c_end + 1 < len(cand_stems)
                        and doc_stems[d_end + 1] == cand_stems[c_end + 1]
                    ):
                        gaps_used += 1
                        d_end += 2
                        c_end += 2
                    elif (
                        gaps_used < 3
                        and d_end + 1 < len(doc_stems)
                        and doc_stems[d_end + 1] == cs
                    ):
                        gaps_used += 1
                        d_end += 2
                        c_end += 1
                    elif (
                        gaps_used < 3
                        and c_end + 1 < len(cand_stems)
                        and ds == cand_stems[c_end + 1]
                    ):
                        gaps_used += 1
                        d_end += 1
                        c_end += 2
                    else:
                        break

                span_len = d_end - d_start
                if span_len >= min_match_words:
                    exact_matches = sum(
                        1
                        for k_off in range(min(span_len, c_end - s_idx))
                        if doc_tokens[d_start + k_off].normalized
                        == cand_tokens[s_idx + k_off].normalized
                    )
                    ratio = max(
                        0.78,
                        min(
                            0.96,
                            0.85 + 0.11 * (exact_matches / max(1, span_len)),
                        ),
                    )
                    matched_intervals.append(
                        (
                            d_start,
                            d_end,
                            s_idx,
                            c_end,
                            ratio,
                            "L1_NEAR_VERBATIM",
                        )
                    )
                    best_s_ext = max(best_s_ext, span_len)

            s_idx += max(1, best_s_ext // 2)

        merged_cand = [
            iv
            for iv in _merge_candidate_intervals(matched_intervals)
            if (iv[1] - iv[0]) >= min_match_words
        ]

        # --- Pass B: Inverted-Index Pre-filtered RapidFuzz Paraphrase (L2) ---
        cand_sentences: list[tuple[str, str, frozenset[str]]] = []
        cand_word_index: dict[str, list[int]] = {}
        for s in _SENTENCE_SPLIT_RE.split(cand.full_text):
            stripped = s.strip()
            if len(stripped.split()) >= 7:
                low = stripped.lower()
                cset = _content_word_set(low)
                if len(cset) >= 3:
                    cs_idx = len(cand_sentences)
                    cand_sentences.append((stripped, low, cset))
                    for cw in cset:
                        cand_word_index.setdefault(cw, []).append(cs_idx)

        if cand_sentences:
            for ds_start, ds_end, ds_norm_text, ds_cset in doc_sentences:
                if len(ds_cset) < 3 or _interval_covered(
                    ds_start, ds_end, merged_cand
                ):
                    continue
                overlap_counts: dict[int, int] = {}
                for cw in ds_cset:
                    postings = cand_word_index.get(cw)
                    if postings:
                        for cs_idx in postings:
                            overlap_counts[cs_idx] = overlap_counts.get(cs_idx, 0) + 1
                best_score = 0.0
                best_excerpt = ""
                for cs_idx, shared_cnt in overlap_counts.items():
                    if shared_cnt < 3:
                        continue
                    cs_raw, cs_low, _ = cand_sentences[cs_idx]
                    score = fuzz.token_set_ratio(ds_norm_text, cs_low) / 100.0
                    if score > best_score:
                        best_score = score
                        best_excerpt = cs_raw
                if best_score >= 0.78 and (ds_end - ds_start) >= 7:
                    spans.append(
                        _build_span(
                            raw_text=raw_text,
                            doc_tokens=doc_tokens,
                            zones=zones,
                            cand=cand,
                            d_start=ds_start,
                            d_end=ds_end,
                            source_excerpt=best_excerpt[:420],
                            ratio=round(best_score, 3),
                            layer="L2_PARAPHRASE",
                        )
                    )

        # --- Pass C: Optional Pluggable Semantic/Cross-Lingual Matcher (L2/L3) ---
        if semantic_matcher is not None and doc_sent_triples:
            for s_start, s_end, s_score, s_excerpt, s_layer in semantic_matcher(
                doc_sent_triples, cand
            ):
                if (
                    0 <= s_start < s_end <= len(doc_tokens)
                    and (s_end - s_start) >= min_match_words
                    and not _interval_covered(s_start, s_end, merged_cand)
                ):
                    resolved_layer: MatchLayer = (
                        "L3_CROSS_LINGUAL"
                        if s_layer == "L3_CROSS_LINGUAL"
                        else "L2_PARAPHRASE"
                    )
                    spans.append(
                        _build_span(
                            raw_text=raw_text,
                            doc_tokens=doc_tokens,
                            zones=zones,
                            cand=cand,
                            d_start=s_start,
                            d_end=s_end,
                            source_excerpt=s_excerpt[:420],
                            ratio=round(max(0.0, min(1.0, s_score)), 3),
                            layer=resolved_layer,
                        )
                    )

        for d_start, d_end, c_start, c_end, ratio, layer in merged_cand:
            c_char_s = cand_tokens[c_start].char_start
            c_char_e = cand_tokens[min(c_end - 1, len(cand_tokens) - 1)].char_end
            excerpt = cand.full_text[c_char_s:c_char_e].strip()[:420]
            spans.append(
                _build_span(
                    raw_text=raw_text,
                    doc_tokens=doc_tokens,
                    zones=zones,
                    cand=cand,
                    d_start=d_start,
                    d_end=d_end,
                    source_excerpt=excerpt,
                    ratio=round(ratio, 3),
                    layer=layer,
                )
            )

    spans.sort(
        key=lambda s: (
            s.doc_token_start,
            -(s.doc_token_end - s.doc_token_start),
            s.corpus_id,
        )
    )
    return spans


def _build_span(
    raw_text: str,
    doc_tokens: list[WordToken],
    zones: list[DocumentZone],
    cand: CorpusCandidate,
    d_start: int,
    d_end: int,
    source_excerpt: str,
    ratio: float,
    layer: MatchLayer,
) -> RawMatchSpan:
    char_start = doc_tokens[d_start].char_start
    char_end = doc_tokens[d_end - 1].char_end
    matched_text = raw_text[char_start:char_end]
    word_count = d_end - d_start

    is_quote = _overlaps_zone(d_start, d_end, zones, "INLINE_QUOTE")
    is_bib = _overlaps_zone(d_start, d_end, zones, "BIBLIOGRAPHY")
    is_abs = _overlaps_zone(d_start, d_end, zones, "ABSTRACT")
    has_cite = _has_nearby_citation(d_start, d_end, zones)
    is_short_ref = word_count <= 8 and has_cite
    group = classify_match_group(is_quote=is_quote, has_citation=has_cite or is_bib)

    digest = hashlib.blake2b(
        f"{cand.corpus_id}:{d_start}:{d_end}:{layer}".encode(),
        digest_size=6,
    ).hexdigest()

    return RawMatchSpan(
        span_id=f"sp-{digest}",
        corpus_id=cand.corpus_id,
        source_title=cand.title,
        source_domain=cand.domain,
        source_category=cand.source_category,
        source_url=cand.source_url,
        match_layer=layer,
        match_group=group,
        doc_char_start=char_start,
        doc_char_end=char_end,
        doc_token_start=d_start,
        doc_token_end=d_end,
        word_count=word_count,
        similarity_ratio=ratio,
        matched_text=matched_text,
        source_excerpt=source_excerpt,
        is_quote=is_quote,
        is_bibliography=is_bib,
        is_short_ref=is_short_ref,
        is_abstract=is_abs,
    )


def _merge_candidate_intervals(
    intervals: list[tuple[int, int, int, int, float, MatchLayer]]
) -> list[tuple[int, int, int, int, float, MatchLayer]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda x: (x[0], -x[1]))
    merged: list[tuple[int, int, int, int, float, MatchLayer]] = [ordered[0]]
    for cur in ordered[1:]:
        prev = merged[-1]
        doc_gap = cur[0] - prev[1]
        cand_gap = cur[2] - prev[3]
        overlaps_or_adjacent = doc_gap <= 0
        near_gapped_bridge = 0 < doc_gap <= 2 and 0 <= cand_gap <= 3
        if overlaps_or_adjacent or near_gapped_bridge:
            merged_layer: MatchLayer = (
                "L0_EXACT"
                if overlaps_or_adjacent
                and prev[5] == "L0_EXACT"
                and cur[5] == "L0_EXACT"
                else "L1_NEAR_VERBATIM"
            )
            new_end = max(prev[1], cur[1])
            merged_len = max(1, new_end - prev[0])
            if near_gapped_bridge:
                covered = (prev[1] - prev[0]) + (cur[1] - cur[0])
                adj_ratio = max(
                    0.76,
                    min(prev[4], cur[4], covered / merged_len),
                )
            else:
                adj_ratio = max(prev[4], cur[4])
            merged[-1] = (
                prev[0],
                new_end,
                min(prev[2], cur[2]),
                max(prev[3], cur[3]),
                round(adj_ratio, 3),
                merged_layer,
            )
        else:
            merged.append(cur)
    return merged


def _interval_covered(
    d_start: int,
    d_end: int,
    intervals: list[tuple[int, int, int, int, float, MatchLayer]],
) -> bool:
    threshold = max(3, (d_end - d_start) // 2)
    for a, b, _, _, _, _ in intervals:
        if a >= d_end:
            break
        if min(d_end, b) - max(d_start, a) >= threshold:
            return True
    return False


def _extract_sentence_windows(
    raw_text: str, doc_tokens: list[WordToken]
) -> list[tuple[int, int, str, frozenset[str]]]:
    """Single-pass O(T) two-pointer sentence window extractor."""
    windows: list[tuple[int, int, str, frozenset[str]]] = []
    cursor = 0
    tok_cursor = 0
    n_tokens = len(doc_tokens)

    for seg in _SENTENCE_SPLIT_RE.split(raw_text):
        pos = raw_text.find(seg, cursor)
        if pos < 0:
            continue
        cursor = pos + len(seg)
        seg_end = cursor

        while tok_cursor < n_tokens and doc_tokens[tok_cursor].char_end <= pos:
            tok_cursor += 1
        tok_s = tok_cursor
        scan = tok_cursor
        while scan < n_tokens and doc_tokens[scan].char_start < seg_end:
            scan += 1
        tok_e = scan

        if tok_e - tok_s >= 7:
            norm = " ".join(t.normalized for t in doc_tokens[tok_s:tok_e])
            windows.append((tok_s, tok_e, norm, _content_word_set(norm)))
    return windows
