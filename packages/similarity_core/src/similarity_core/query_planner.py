"""Domain-agnostic 2-Pass Adaptive Short-Phrase Query Planner for Sovereign Deep v6."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .language import LanguageCode, detect_text_language
from .models import DocumentZone, WordToken
from .winnowing import (
    STOPWORDS_ID_EN,
    extract_high_entropy_queries,
    extract_stratified_academic_queries,
)

_TOKEN_CLEAN_RE = re.compile(r"[A-Za-z0-9\-]{2,}")


@dataclass(frozen=True)
class AdaptiveQueryPlan:
    """Multi-channel query plan spanning scholarly APIs, Wiki, and 2-pass web."""

    detected_language: LanguageCode
    scholarly_queries: tuple[str, ...]
    wikipedia_queries: tuple[str, ...]
    web_queries: tuple[str, ...]


def _compact_anchor(phrase: str, max_words: int = 5) -> str:
    raw = _TOKEN_CLEAN_RE.findall(phrase.lower())
    chosen: list[str] = []
    seen: set[str] = set()
    for w in raw:
        if w in STOPWORDS_ID_EN or w in seen or w.isdigit() or len(w) < 3:
            continue
        seen.add(w)
        chosen.append(w)
        if len(chosen) >= max_words:
            break
    return " ".join(chosen)


def _body_bounds(
    raw_text: str, tokens: list[WordToken], zones: list[DocumentZone]
) -> tuple[int, int]:
    bib_tok = len(tokens)
    bib_char = len(raw_text)
    for z in zones:
        if z.zone_type == "BIBLIOGRAPHY":
            bib_tok = min(bib_tok, z.token_start)
            bib_char = min(bib_char, z.char_start)
    return (bib_tok, bib_char)


def plan_adaptive_queries(
    raw_text: str,
    tokens: list[WordToken],
    zones: list[DocumentZone],
    *,
    title: str = "",
    max_web_queries: int = 36,
) -> AdaptiveQueryPlan:
    """Build domain-agnostic stratified short-phrase queries (24-45 for full theses)."""
    bib_tok, bib_char = _body_bounds(raw_text, tokens, zones)
    body_tokens = tokens[:bib_tok]
    body_text = raw_text[:bib_char]
    n_body = len(body_tokens)
    lang = detect_text_language(body_text[:10_000] or raw_text[:10_000])

    # Scale web query cap adaptively: 12..45 bounded by caller max_web_queries
    target_web = max(12, min(45, max_web_queries))
    if n_body < 600:
        target_web = min(target_web, 14)
    elif n_body < 2500:
        target_web = min(target_web, 24)

    base = extract_stratified_academic_queries(
        raw_text,
        tokens,
        zones,
        max_queries=min(36, max(12, target_web)),
    )

    scholarly: list[str] = []
    seen_s: set[str] = set()

    def _add_s(q: str) -> None:
        cleaned = " ".join(q.split()).strip()[:140]
        key = cleaned.lower()
        if len(cleaned) >= 16 and key not in seen_s:
            seen_s.add(key)
            scholarly.append(cleaned)

    if len(title.split()) >= 3:
        _add_s(title)
    for q in base["scholarly"]:
        _add_s(q)

    # Stratified domain-agnostic short phrases (8-9 words) across 10 strata
    web_phrases: list[str] = []
    seen_w: set[str] = set()

    def _add_w(q: str) -> None:
        cleaned = " ".join(q.split()).strip()[:150]
        key = cleaned.lower()
        if len(cleaned) >= 18 and key not in seen_w and len(web_phrases) < target_web:
            seen_w.add(key)
            web_phrases.append(cleaned)

    # 1. Citation-anchored phrases (domain-agnostic across Law, Econ, CS, Edu)
    cite_zones = [
        z
        for z in zones
        if z.zone_type == "INLINE_CITATION" and z.token_start < bib_tok
    ]
    if cite_zones:
        cite_cap = max(4, target_web // 4)
        step = max(1, len(cite_zones) // cite_cap)
        for z in cite_zones[::step]:
            lo = max(0, z.token_start - 9)
            seg = body_tokens[lo : z.token_start]
            if len(seg) >= 6:
                _add_w(" ".join(t.normalized for t in seg))

    # 2. Evenly spaced high-entropy 8-word phrases across the body (Bab I -> V)
    if n_body >= 16:
        strata = min(12, max(4, target_web // 2))
        chunk_sz = max(16, n_body // strata)
        per_stratum = max(1, (target_web - len(web_phrases) + strata - 1) // strata)
        for s_idx in range(strata):
            lo = s_idx * chunk_sz
            hi = (
                n_body
                if s_idx == strata - 1
                else min(n_body, (s_idx + 1) * chunk_sz)
            )
            for phrase in extract_high_entropy_queries(
                body_tokens[lo:hi],
                max_queries=max(2, per_stratum),
                phrase_len=8,
            ):
                _add_w(phrase)
                _add_s(phrase)

    # 3. Mix ~25% Indonesian campus/journal site-targeted queries for ID/mixed documents
    site_quota = max(4, target_web // 4)
    if lang in ("id", "mixed"):
        site_prefixes = (
            "site:.ac.id",
            "site:neliti.com",
            "site:.ac.id",
            "site:ejournal.",
        )
        site_added = 0
        # Reserve space at tail of web_phrases for site-targeted queries
        trim_limit = max(6, target_web - site_quota)
        web_phrases = web_phrases[:trim_limit]
        seen_w = {q.lower() for q in web_phrases}
        for idx, base_q in enumerate(list(web_phrases)):
            if site_added >= site_quota or len(web_phrases) >= target_web:
                break
            anchor = _compact_anchor(base_q, max_words=5)
            if len(anchor.split()) < 3:
                continue
            prefix = site_prefixes[idx % len(site_prefixes)]
            candidate_q = f"{prefix} {anchor}"
            if candidate_q.lower() not in seen_w:
                seen_w.add(candidate_q.lower())
                web_phrases.append(candidate_q)
                site_added += 1

    # Fill any remaining budget from base scholarly phrases
    for q in scholarly:
        if len(web_phrases) >= target_web:
            break
        _add_w(q)

    return AdaptiveQueryPlan(
        detected_language=lang,
        scholarly_queries=tuple(scholarly[:40]),
        wikipedia_queries=tuple(base["wikipedia"][:12]),
        web_queries=tuple(web_phrases[:target_web]),
    )


def build_pass2_neighbor_queries(
    tokens: list[WordToken],
    zones: list[DocumentZone],
    *,
    matched_ranges: list[tuple[int, int]],
    max_queries: int = 12,
    phrase_len: int = 8,
) -> list[str]:
    """Pass-2 probing: sample un-matched neighbor phrases near Pass-1 hits."""
    if not tokens or not matched_ranges or max_queries <= 0:
        return []
    bib_tok = len(tokens)
    for z in zones:
        if z.zone_type == "BIBLIOGRAPHY":
            bib_tok = min(bib_tok, z.token_start)

    out: list[str] = []
    seen: set[str] = set()
    for m_start, m_end in matched_ranges:
        if len(out) >= max_queries:
            break
        # Probe window immediately preceding and immediately following the matched span
        windows = [
            (max(0, m_start - 18), max(0, m_start - 2)),
            (min(bib_tok, m_end + 2), min(bib_tok, m_end + 20)),
        ]
        for lo, hi in windows:
            if hi - lo < phrase_len or len(out) >= max_queries:
                continue
            phrases = extract_high_entropy_queries(
                tokens[lo:hi], max_queries=1, phrase_len=phrase_len
            )
            for p in phrases:
                key = p.lower()
                if key not in seen and len(p.split()) >= 5:
                    seen.add(key)
                    out.append(p)
                    if len(out) >= max_queries:
                        break
    return out
