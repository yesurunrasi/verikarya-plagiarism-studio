"""VeriKarya Pure Domain Similarity Core Package."""

from .aligner import align_document_against_corpus, classify_match_group
from .collusion import (
    PeerCollusionPair,
    PeerSubmissionDoc,
    compute_peer_collusion_pairs,
)
from .document_parser import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_BYTES,
    DocumentParseError,
    ParsedDocument,
    parse_document_bytes,
    validate_magic_bytes,
)
from .forensics import detect_forensic_flags, fold_confusables
from .interval_union import (
    compute_turnitin_metrics,
    merge_token_intervals,
    union_word_count,
)
from .language import LanguageCode, detect_text_language
from .models import (
    CorpusCandidate,
    DocumentZone,
    FilterConfig,
    ForensicFlag,
    MatchGroupStat,
    MatchGroupType,
    MatchLayer,
    RankedSourceSummary,
    RawMatchSpan,
    SourceCategory,
    TurnitinMetrics,
    WordToken,
)
from .query_planner import (
    AdaptiveQueryPlan,
    build_pass2_neighbor_queries,
    plan_adaptive_queries,
)
from .stemming import (
    CachedBilingualStemmer,
    get_bilingual_stemmer,
)
from .winnowing import (
    compute_winnowing_hashes,
    extract_high_entropy_queries,
    extract_stratified_academic_queries,
)
from .zoning import detect_document_zones, extract_sections, tokenize_document

__all__ = [
    "ALLOWED_EXTENSIONS",
    "AdaptiveQueryPlan",
    "CachedBilingualStemmer",
    "CorpusCandidate",
    "DocumentParseError",
    "DocumentZone",
    "FilterConfig",
    "ForensicFlag",
    "LanguageCode",
    "MAX_FILE_BYTES",
    "MatchGroupStat",
    "MatchGroupType",
    "MatchLayer",
    "ParsedDocument",
    "PeerCollusionPair",
    "PeerSubmissionDoc",
    "RankedSourceSummary",
    "RawMatchSpan",
    "SourceCategory",
    "TurnitinMetrics",
    "WordToken",
    "align_document_against_corpus",
    "build_pass2_neighbor_queries",
    "classify_match_group",
    "compute_peer_collusion_pairs",
    "compute_turnitin_metrics",
    "compute_winnowing_hashes",
    "detect_document_zones",
    "detect_forensic_flags",
    "detect_text_language",
    "extract_high_entropy_queries",
    "extract_sections",
    "extract_stratified_academic_queries",
    "fold_confusables",
    "get_bilingual_stemmer",
    "merge_token_intervals",
    "parse_document_bytes",
    "plan_adaptive_queries",
    "tokenize_document",
    "union_word_count",
    "validate_magic_bytes",
]
