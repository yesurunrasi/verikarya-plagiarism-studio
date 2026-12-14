"""Paragraph-level language segmentation for bilingual (ID/EN) AI detection routing."""

from __future__ import annotations

import re
from dataclasses import dataclass

from similarity_core.language import detect_text_language

from .models import AiLanguageCode

_PARA_RE = re.compile(r"(?:[^\n]+(?:\n(?!\s*\n)[^\n]+)*)")


@dataclass(frozen=True)
class ParagraphLanguageSegment:
    """One prose paragraph tagged with its detected language and raw char bounds."""

    char_start: int
    char_end: int
    text: str
    word_count: int
    language: AiLanguageCode


def segment_paragraphs_by_language(raw_text: str) -> list[ParagraphLanguageSegment]:
    """Split manuscript into non-empty paragraphs tagged via lingua ID/EN detection."""
    segments: list[ParagraphLanguageSegment] = []
    for m in _PARA_RE.finditer(raw_text or ""):
        chunk = m.group(0).strip()
        if not chunk:
            continue
        words = chunk.split()
        lead_ws = len(m.group(0)) - len(m.group(0).lstrip())
        lang = detect_text_language(chunk)
        segments.append(
            ParagraphLanguageSegment(
                char_start=m.start() + lead_ws,
                char_end=m.start() + lead_ws + len(chunk),
                text=chunk,
                word_count=len(words),
                language=lang,
            )
        )
    return segments
