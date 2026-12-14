"""Pure domain models for VeriKarya similarity analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SourceCategory = Literal["INTERNET", "PUBLICATION", "STUDENT_PAPER"]
MatchLayer = Literal[
    "L0_EXACT", "L1_NEAR_VERBATIM", "L2_PARAPHRASE", "L3_CROSS_LINGUAL"
]
MatchGroupType = Literal[
    "not_cited", "missing_quotes", "missing_citation", "cited_quoted"
]
ZoneType = Literal[
    "ABSTRACT", "BODY", "INLINE_QUOTE", "INLINE_CITATION", "BIBLIOGRAPHY"
]


@dataclass(frozen=True)
class WordToken:
    """Single word token anchored to raw character offsets in the document."""

    index: int
    raw: str
    normalized: str
    char_start: int
    char_end: int


@dataclass(frozen=True)
class DocumentZone:
    """Structural region of a manuscript used for real-time exclusion filtering."""

    zone_type: ZoneType
    char_start: int
    char_end: int
    token_start: int
    token_end: int
    label: str = ""


@dataclass(frozen=True)
class ForensicFlag:
    """Anti-evasion forensic finding detected prior to text normalization."""

    flag_type: Literal["HOMOGLYPH", "ZERO_WIDTH", "BIDI_OVERRIDE", "HIDDEN_TEXT"]
    severity: Literal["HIGH", "MEDIUM"]
    word: str
    char_offset: int
    bad_char: str
    bad_codepoint: str
    expected_char: str
    expected_codepoint: str
    description: str


@dataclass(frozen=True)
class CorpusCandidate:
    """Reference corpus document passed into the deterministic aligner."""

    corpus_id: str
    title: str
    domain: str
    source_category: SourceCategory
    source_url: str | None
    full_text: str
    oa_pdf_url: str | None = None


@dataclass(frozen=True)
class RawMatchSpan:
    """Aligned character & token span matching a reference corpus document."""

    span_id: str
    corpus_id: str
    source_title: str
    source_domain: str
    source_category: SourceCategory
    source_url: str | None
    match_layer: MatchLayer
    match_group: MatchGroupType
    doc_char_start: int
    doc_char_end: int
    doc_token_start: int
    doc_token_end: int
    word_count: int
    similarity_ratio: float
    matched_text: str
    source_excerpt: str
    is_quote: bool
    is_bibliography: bool
    is_short_ref: bool
    is_abstract: bool = False


@dataclass(frozen=True)
class FilterConfig:
    """Real-time Turnitin-compatible exclusion filter parameters."""

    exclude_quotes: bool = False
    exclude_bibliography: bool = False
    exclude_citations: bool = False
    exclude_abstract: bool = False
    exclude_small_match_words: int = 0
    exclude_small_match_pct: int = 0
    excluded_source_ids: frozenset[str] = field(default_factory=frozenset)
    excluded_span_ids: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class RankedSourceSummary:
    """Aggregated Source row matching Turnitin Originality Report format."""

    rank: int
    color_index: int
    corpus_id: str
    title: str
    domain: str
    source_category: SourceCategory
    source_url: str | None
    match_layer: MatchLayer
    matched_words: int
    similarity_pct: int
    exact_pct: float
    match_count: int
    sample_excerpt: str
    overlapping_sources: tuple[str, ...] = ()
    full_matched_words: int = 0
    full_similarity_pct: int = 0
    is_primary: bool = True


@dataclass(frozen=True)
class MatchGroupStat:
    """Breakdown stat for one of Turnitin's 4 Enhanced Match Groups."""

    group_id: MatchGroupType
    matched_words: int
    similarity_pct: int
    block_count: int


@dataclass(frozen=True)
class TurnitinMetrics:
    """Complete Interval-Union metrics with 1:1 Turnitin index semantics."""

    total_words: int
    matched_words: int
    similarity_index_pct: int
    internet_sources_pct: int
    publications_pct: int
    student_papers_pct: int
    active_spans: tuple[RawMatchSpan, ...]
    ranked_sources: tuple[RankedSourceSummary, ...]
    match_groups: dict[MatchGroupType, MatchGroupStat]
    primary_span_ids: frozenset[str]
    all_sources: tuple[RankedSourceSummary, ...] = ()
    top_source_largest_matched_words: int = 0
    eligible_words: int = 0
    scoring_version: int = 1
