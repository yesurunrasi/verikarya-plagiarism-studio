"""UU Hak Cipta 28/2014-aware overlapping corpus chunker with Winnowing fingerprints."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

from similarity_core.winnowing import compute_winnowing_hashes
from similarity_core.zoning import tokenize_document

LicenseClass = Literal[
    "OPEN_ACCESS_CC",
    "FAIR_USE_EXCERPT",
    "PROPRIETARY_HASH_ONLY",
]

FAIR_USE_MAX_CHARS = 500
DEFAULT_CHUNK_WORDS = 250
DEFAULT_OVERLAP_WORDS = 50


@dataclass(frozen=True)
class CorpusChunkSpec:
    """One overlapping corpus chunk with Winnowing hashes & legal text slice."""

    chunk_index: int
    language_code: str
    license_class: LicenseClass
    chunk_text: str | None
    stemmed_text: str
    winnowing_hashes: tuple[int, ...]


def classify_license_from_rights(rights_values: list[str]) -> LicenseClass:
    """Classify OAI dc:rights into OPEN_ACCESS_CC vs FAIR_USE_EXCERPT."""
    joined = " ".join(rights_values).lower()
    open_markers = (
        "creativecommons.org/licenses",
        "cc-by",
        "cc by",
        "cc0",
        "public domain",
        "open access",
    )
    if any(marker in joined for marker in open_markers):
        return "OPEN_ACCESS_CC"
    return "FAIR_USE_EXCERPT"


def chunk_text_for_corpus(
    full_text: str,
    *,
    license_class: LicenseClass = "FAIR_USE_EXCERPT",
    language_code: str = "id",
    chunk_words: int = DEFAULT_CHUNK_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> list[CorpusChunkSpec]:
    """Split corpus text into 250-word overlapping chunks with Winnowing hashes.

    UU Hak Cipta No. 28/2014 compliance:
    - OPEN_ACCESS_CC: stores full chunk text for alignment & evidence snippet.
    - FAIR_USE_EXCERPT: stores <= 500-char excerpt while indexing full hashes.
    - PROPRIETARY_HASH_ONLY: stores None text and keeps hashes only.
    """
    cleaned = " ".join((full_text or "").split())
    if not cleaned:
        return []

    words = cleaned.split(" ")
    size = max(30, chunk_words)
    step = max(15, size - max(0, min(overlap_words, size - 10)))

    chunks: list[CorpusChunkSpec] = []
    idx = 0
    pos = 0
    total = len(words)

    while pos < total:
        window_words = words[pos : pos + size]
        window_text = " ".join(window_words)
        tokens = tokenize_document(window_text)
        hashes = tuple(
            dict.fromkeys(h for h, _ in compute_winnowing_hashes(tokens))
        )
        if not hashes and tokens:
            # Short tail chunk fallback: deterministic blake2b hash across workers
            tail_str = " ".join(t.normalized for t in tokens[:5]).encode("utf-8")
            tail_hash = int.from_bytes(
                hashlib.blake2b(tail_str, digest_size=8).digest(), "big"
            ) & ((1 << 62) - 1)
            hashes = (tail_hash,)

        if license_class == "OPEN_ACCESS_CC":
            stored_text: str | None = window_text
        elif license_class == "PROPRIETARY_HASH_ONLY":
            stored_text = None
        else:
            stored_text = window_text[:FAIR_USE_MAX_CHARS]

        chunks.append(
            CorpusChunkSpec(
                chunk_index=idx,
                language_code=language_code,
                license_class=license_class,
                chunk_text=stored_text,
                stemmed_text="",
                winnowing_hashes=hashes,
            )
        )
        idx += 1
        if pos + size >= total:
            break
        pos += step

    return chunks
