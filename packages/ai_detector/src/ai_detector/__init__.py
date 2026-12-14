"""VeriKarya Turnitin-2026 Calibrated AI Writing Detection Package."""

from .analyzer import (
    MAX_QUALIFYING_WORDS,
    MIN_QUALIFYING_WORDS,
    analyze_ai_writing,
    detect_language,
    extract_qualifying_prose_blocks,
)
from .models import (
    TURNITIN_AI_CAVEAT,
    AiDetectionResult,
    AiDetectionStatus,
    AiHighlightCategory,
    AiHighlightSpan,
    AiLanguageCode,
    AiProviderConfig,
    apply_turnitin_ai_calibration,
)
from .providers import (
    AI_PROVIDER_ALLOWED_HOSTS,
    detect_ai_writing_async,
    resolve_language_aware_providers,
)
from .router import (
    ParagraphLanguageSegment,
    segment_paragraphs_by_language,
)

__all__ = [
    "AI_PROVIDER_ALLOWED_HOSTS",
    "MAX_QUALIFYING_WORDS",
    "MIN_QUALIFYING_WORDS",
    "TURNITIN_AI_CAVEAT",
    "AiDetectionResult",
    "AiDetectionStatus",
    "AiHighlightCategory",
    "AiHighlightSpan",
    "AiLanguageCode",
    "AiProviderConfig",
    "ParagraphLanguageSegment",
    "analyze_ai_writing",
    "apply_turnitin_ai_calibration",
    "detect_ai_writing_async",
    "detect_language",
    "extract_qualifying_prose_blocks",
    "resolve_language_aware_providers",
    "segment_paragraphs_by_language",
]
