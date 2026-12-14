"""Typed domain models for Turnitin 2026 calibrated AI Writing Detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

AiDetectionStatus = Literal[
    "CLEAN",
    "LOW_CONFIDENCE_MASKED",
    "DETECTED",
    "UNAVAILABLE",
]
AiHighlightCategory = Literal["AI_GENERATED", "AI_PARAPHRASED"]
AiLanguageCode = Literal["id", "en", "mixed", "other"]


@dataclass(frozen=True)
class AiHighlightSpan:
    """Single prose block flagged as likely AI-generated or AI-paraphrased."""

    span_id: str
    char_start: int
    char_end: int
    word_count: int
    probability: float
    category: AiHighlightCategory
    text_excerpt: str
    signals: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiDetectionResult:
    """Turnitin 2026 aligned AI Writing Detection evaluation payload."""

    status: AiDetectionStatus
    overall_ai_pct: int | None
    raw_ai_pct: int
    display_label: str
    ai_generated_pct: int
    ai_paraphrased_pct: int
    qualifying_word_count: int
    total_word_count: int
    language: AiLanguageCode
    provider: str
    caveat_note: str
    signals: dict[str, float] = field(default_factory=dict)
    highlighted_spans: tuple[AiHighlightSpan, ...] = ()


@dataclass(frozen=True)
class AiProviderConfig:
    """Pluggable commercial & local AI detector configuration."""

    provider: str = (
        "auto"  # auto|local|gptzero|pangram|originality|copyleaks|winston|sapling
    )
    gptzero_api_key: str = ""
    pangram_api_key: str = ""
    originality_api_key: str = ""
    sapling_api_key: str = ""
    winston_api_key: str = ""
    copyleaks_email: str = ""
    copyleaks_api_key: str = ""
    timeout_seconds: float = 12.0


TURNITIN_AI_CAVEAT = (
    "Persentase deteksi AI menunjukkan estimasi probabilistik teks prosa yang "
    "berpotensi dihasilkan atau diparafrasekan oleh model bahasa besar (LLM). "
    "Sesuai pedoman Turnitin 2026, skor 1%–19% disamarkan menjadi '*%' tanpa "
    "sorotan untuk mencegah positif palsu, dan hasil ini tidak boleh dijadikan "
    "satu-satunya dasar sanksi akademik tanpa tinjauan manusia."
)


def apply_turnitin_ai_calibration(
    *,
    raw_ai_pct: int,
    ai_generated_pct: int,
    ai_paraphrased_pct: int,
    qualifying_word_count: int,
    total_word_count: int,
    language: AiLanguageCode,
    provider: str,
    signals: dict[str, float],
    candidate_spans: list[AiHighlightSpan],
    min_qualifying_words: int = 300,
) -> AiDetectionResult:
    """Enforce official Turnitin 2024-2026 thresholds (<300w N/A, 1-19% *%)."""
    clamped_raw = max(0, min(100, int(round(raw_ai_pct))))
    clamped_gen = max(0, min(100, int(round(ai_generated_pct))))
    clamped_para = max(0, min(100, int(round(ai_paraphrased_pct))))

    if qualifying_word_count < min_qualifying_words:
        return AiDetectionResult(
            status="UNAVAILABLE",
            overall_ai_pct=None,
            raw_ai_pct=clamped_raw,
            display_label="N/A",
            ai_generated_pct=0,
            ai_paraphrased_pct=0,
            qualifying_word_count=qualifying_word_count,
            total_word_count=total_word_count,
            language=language,
            provider=provider,
            caveat_note=(
                f"Deteksi AI Turnitin mensyaratkan minimal {min_qualifying_words} kata "
                f"teks prosa kualifikasi (terdeteksi {qualifying_word_count} kata)."
            ),
            signals=signals,
            highlighted_spans=(),
        )

    if clamped_raw <= 0:
        return AiDetectionResult(
            status="CLEAN",
            overall_ai_pct=0,
            raw_ai_pct=0,
            display_label="0%",
            ai_generated_pct=0,
            ai_paraphrased_pct=0,
            qualifying_word_count=qualifying_word_count,
            total_word_count=total_word_count,
            language=language,
            provider=provider,
            caveat_note=TURNITIN_AI_CAVEAT,
            signals=signals,
            highlighted_spans=(),
        )

    if clamped_raw < 20:
        # Turnitin July 2024 - Dec 2026 rule: mask 1%-19% as *% with zero highlights
        return AiDetectionResult(
            status="LOW_CONFIDENCE_MASKED",
            overall_ai_pct=None,
            raw_ai_pct=clamped_raw,
            display_label="*%",
            ai_generated_pct=0,
            ai_paraphrased_pct=0,
            qualifying_word_count=qualifying_word_count,
            total_word_count=total_word_count,
            language=language,
            provider=provider,
            caveat_note=TURNITIN_AI_CAVEAT,
            signals=signals,
            highlighted_spans=(),
        )

    return AiDetectionResult(
        status="DETECTED",
        overall_ai_pct=clamped_raw,
        raw_ai_pct=clamped_raw,
        display_label=f"{clamped_raw}%",
        ai_generated_pct=clamped_gen,
        ai_paraphrased_pct=clamped_para,
        qualifying_word_count=qualifying_word_count,
        total_word_count=total_word_count,
        language=language,
        provider=provider,
        caveat_note=TURNITIN_AI_CAVEAT,
        signals=signals,
        highlighted_spans=tuple(candidate_spans),
    )
