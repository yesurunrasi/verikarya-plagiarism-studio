"""Thread-safe paragraph & document language detection (ID/EN/mixed) via lingua."""

from __future__ import annotations

import logging
import re
import threading
from typing import Literal

logger = logging.getLogger(__name__)

LanguageCode = Literal["id", "en", "mixed", "other"]

_WORD_RE = re.compile(r"[A-Za-z\u00C0-\u024F]{2,}")
_ID_MARKERS = frozenset(
    {
        "yang", "dan", "di", "dari", "untuk", "dengan", "pada", "adalah", "dalam",
        "oleh", "sebagai", "bahwa", "ini", "itu", "atau", "tidak", "dapat", "telah",
        "akan", "juga", "secara", "serta", "sehingga", "merupakan", "tersebut",
        "penelitian", "metode", "berdasarkan", "hasil", "pasal", "hukum",
    }
)
_EN_MARKERS = frozenset(
    {
        "the", "and", "of", "to", "in", "that", "is", "for", "with", "as", "by",
        "are", "this", "from", "be", "or", "which", "on", "at", "an", "these",
        "their", "into", "while", "however", "moreover", "therefore", "study",
    }
)

_DETECTOR_LOCK = threading.Lock()
_LINGUA_DETECTOR: object | None = None
_LINGUA_INIT_DONE = False


def _get_lingua_detector() -> object | None:
    """Lazily initialize compact ID+EN+MS lingua detector (fast startup, low RAM)."""
    global _LINGUA_DETECTOR, _LINGUA_INIT_DONE
    if _LINGUA_INIT_DONE:
        return _LINGUA_DETECTOR
    with _DETECTOR_LOCK:
        if _LINGUA_INIT_DONE:
            return _LINGUA_DETECTOR
        try:
            from lingua import Language, LanguageDetectorBuilder

            _LINGUA_DETECTOR = (
                LanguageDetectorBuilder.from_languages(
                    Language.INDONESIAN,
                    Language.ENGLISH,
                    Language.MALAY,
                )
                .with_low_accuracy_mode()
                .build()
            )
        except Exception:
            _LINGUA_DETECTOR = None
        _LINGUA_INIT_DONE = True
        return _LINGUA_DETECTOR


def _detect_via_stopwords(words: list[str]) -> LanguageCode:
    sample = words[:1500]
    id_hits = sum(1 for w in sample if w in _ID_MARKERS)
    en_hits = sum(1 for w in sample if w in _EN_MARKERS)
    total = id_hits + en_hits
    if total < 4:
        return "other"
    id_ratio = id_hits / total
    en_ratio = en_hits / total
    if id_ratio >= 0.70:
        return "id"
    if en_ratio >= 0.70:
        return "en"
    return "mixed"


def detect_text_language(text: str) -> LanguageCode:
    """Detect primary language ('id', 'en', 'mixed', 'other') for a text block."""
    cleaned = " ".join(text.split())
    if len(cleaned) < 20:
        return "other"

    words = [w.lower() for w in _WORD_RE.findall(cleaned[:12_000])]
    if len(words) < 6:
        return "other"

    sw_guess = _detect_via_stopwords(words)
    # Detect mixed bilingual manuscripts (e.g. EN Abstract + ID Bab I)
    if len(cleaned) >= 400 and sw_guess == "mixed":
        return "mixed"

    detector = _get_lingua_detector()
    if detector is not None:
        try:
            confs = detector.compute_language_confidence_values(cleaned[:4000])  # type: ignore[attr-defined]
            id_conf = 0.0
            en_conf = 0.0
            for item in confs:
                iso = str(getattr(item.language, "iso_code_639_1", "")).lower()
                val = float(item.value)
                if "id" in iso or "ms" in iso:
                    id_conf = max(id_conf, val)
                elif "en" in iso:
                    en_conf = max(en_conf, val)
            if id_conf >= 0.30 and en_conf >= 0.30:
                return "mixed"
            if id_conf >= 0.55 and sw_guess != "en":
                return "id"
            if en_conf >= 0.55 and sw_guess != "id":
                return "en"
        except Exception as exc:
            logger.debug("Lingua confidence fallback triggered: %s", exc)

    return sw_guess
