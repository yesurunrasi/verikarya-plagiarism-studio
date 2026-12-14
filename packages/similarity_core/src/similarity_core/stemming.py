"""Thread-safe bilingual (ID + EN) Snowball stemmer with K-T-S-P normalization."""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Literal

import snowballstemmer

from .winnowing import STOPWORDS_ID_EN

StemLang = Literal["id", "en", "mixed", "other"]

_THREAD_LOCAL = threading.local()
_VOWELS = frozenset("aeiou")


def _get_id_stemmer() -> object:
    st = getattr(_THREAD_LOCAL, "id_stemmer", None)
    if st is None:
        st = snowballstemmer.stemmer("indonesian")
        _THREAD_LOCAL.id_stemmer = st
    return st


def _get_en_stemmer() -> object:
    st = getattr(_THREAD_LOCAL, "en_stemmer", None)
    if st is None:
        st = snowballstemmer.stemmer("english")
        _THREAD_LOCAL.en_stemmer = st
    return st


def _canonicalize_id_stem(stem: str) -> str:
    """Align Bahasa Indonesia K-T-S-P nasal-drop stems (me-/pe- vs di-/ber-).

    Example: 'pengembangan' -> 'embang' and 'dikembangkan' -> 'kembang' both
    canonicalize to 'embang'; 'penelitian'/'meneliti'/'diteliti' -> 'elit'.
    """
    out = stem
    if len(out) >= 5 and out[0] in ("k", "t", "p", "r"):
        nxt = out[1]
        if nxt in _VOWELS or (out[0] == "p" and nxt == "r"):
            out = out[1:]
    if len(out) >= 5 and out.endswith("i") and not out.endswith("ai"):
        out = out[:-1]
    return out


@lru_cache(maxsize=65_536)
def _stem_cached(word: str, lang: StemLang) -> str:
    w = word.strip().lower()
    if len(w) < 4 or w in STOPWORDS_ID_EN or not w.isalpha():
        return w

    if lang == "en":
        en_s = _get_en_stemmer()
        return str(en_s.stemWord(w))  # type: ignore[attr-defined]

    if lang == "id":
        id_s = _get_id_stemmer()
        raw_stem = str(id_s.stemWord(w))  # type: ignore[attr-defined]
        return _canonicalize_id_stem(raw_stem)

    # Mixed/other: apply Indonesian stemmer if word changes, else English stemmer
    id_s = _get_id_stemmer()
    id_stem = str(id_s.stemWord(w))  # type: ignore[attr-defined]
    if id_stem != w:
        return _canonicalize_id_stem(id_stem)
    en_s = _get_en_stemmer()
    en_stem = str(en_s.stemWord(w))  # type: ignore[attr-defined]
    if en_stem != w:
        return en_stem
    return _canonicalize_id_stem(w)


class CachedBilingualStemmer:
    """Fast thread-safe LRU-cached Indonesian + English stemmer (BSD-3-Clause)."""

    def stem(self, word: str, lang: StemLang = "mixed") -> str:
        """Return canonical stem for one normalized word."""
        return _stem_cached(word.lower(), lang)

    def stem_tokens(
        self, words: list[str], lang: StemLang = "mixed"
    ) -> list[str]:
        """Stem a token sequence efficiently via bounded LRU cache."""
        return [_stem_cached(w.lower(), lang) for w in words]

    def clear_cache(self) -> None:
        """Clear process-wide stem LRU cache."""
        _stem_cached.cache_clear()


_DEFAULT_STEMMER = CachedBilingualStemmer()


def get_bilingual_stemmer() -> CachedBilingualStemmer:
    """Return shared thread-safe CachedBilingualStemmer instance."""
    return _DEFAULT_STEMMER
