"""Stage 0 structural zoning: anti-evasion tokenization & section parsing."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right

from .forensics import fold_confusables
from .models import DocumentZone, WordToken

# Include Latin, Cyrillic, Greek confusables, and invisible zero-width/bidi chars
# so adversarial obfuscation never splits a word token.
_TOKEN_RE = re.compile(
    r"[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF\u0400-\u04FF"
    r"\u034F\u061C\u200B-\u200F\u2060\uFEFF\u00AD\u202A-\u202E\u2066-\u2069]+",
    re.UNICODE,
)
_QUOTE_RE = re.compile(r'"([^"\n]{12,1200})"|\u201c([^\u201d\n]{12,1200})\u201d')
_BLOCK_QUOTE_RE = re.compile(r"(?m)^(?:>\s+|\t| {4})([^\n]{40,1200})$")
_CITATION_RE = re.compile(
    r"\([A-Z][A-Za-z\s.&,\-]{1,60},\s*(?:19|20)\d{2}[a-z]?"
    r"(?:;\s*[A-Z][A-Za-z\s.&,\-]{1,60},\s*(?:19|20)\d{2}[a-z]?)*\)"
    r"|\b[A-Z][A-Za-z\-]{1,28}"
    r"(?:\s+(?:&|dan|and)\s+[A-Z][A-Za-z\-]{1,28}|\s+(?:et\s+al\.|dkk\.))?"
    r"\s*\((?:19|20)\d{2}[a-z]?\)"
    r"|\[\d{1,3}(?:[-,\s]+\d{1,3})*\]"
)
ABSTRACT_HEADING_RE = re.compile(r"(?im)^\s*(abstrak|abstract)\s*$")
BIBLIOGRAPHY_HEADING_RE = re.compile(
    r"(?im)^\s*(?:(?:bab\s+[ivxlcdm0-9]+|\d+\.?)\s+)?"
    r"(daftar\s+pustaka|daftar\s+referensi|referensi|"
    r"references|bibliography|works\s+cited)\s*$"
)
_SECTION_HEADING_RE = re.compile(
    r"(?im)^\s*(abstrak|abstract|bab\s+[ivxlcdm0-9]+[^\n]*|pendahuluan|"
    r"tinjauan\s+pustaka|landasan\s+teori|"
    r"metodologi(?:\s+penelitian)?|metode\s+penelitian|"
    r"analisis\s*(?:dan|&)\s*perancangan|"
    r"implementasi\s*(?:dan|&)\s*pengujian|"
    r"hasil\s*(?:dan|&)\s*pembahasan|"
    r"kesimpulan(?:\s*(?:dan|&)\s*saran)?|"
    r"simpulan(?:\s*(?:dan|&)\s*saran)?|penutup|"
    r"daftar\s+pustaka|daftar\s+referensi|referensi|references|bibliography)\s*$"
)


def tokenize_document(raw_text: str) -> list[WordToken]:
    """Tokenize raw text while preserving offsets and folding confusables."""
    tokens: list[WordToken] = []
    for match in _TOKEN_RE.finditer(raw_text):
        raw_word = match.group(0)
        norm = fold_confusables(raw_word).lower()
        if not norm:
            continue
        tokens.append(
            WordToken(
                index=len(tokens),
                raw=raw_word,
                normalized=norm,
                char_start=match.start(),
                char_end=match.end(),
            )
        )
    return tokens


def char_span_to_token_range(
    tokens: list[WordToken],
    char_start: int,
    char_end: int,
    *,
    _starts: list[int] | None = None,
    _ends: list[int] | None = None,
) -> tuple[int, int]:
    """Map [char_start, char_end) to token range [tok_start, tok_end) in O(log T)."""
    if not tokens or char_end <= char_start:
        return (0, 0)
    starts = _starts if _starts is not None else [t.char_start for t in tokens]
    ends = _ends if _ends is not None else [t.char_end for t in tokens]

    lo = bisect_right(ends, char_start)
    hi = bisect_left(starts, char_end)
    if lo >= hi:
        return (0, 0)
    return (lo, hi)


def _is_valid_heading_title(title: str) -> bool:
    if not title or len(title) > 85 or "|" in title:
        return False
    if "(" in title or ")" in title:
        return False
    return not (len(title) > 30 and title.endswith("."))


_BODY_CHAPTER_RE = re.compile(r"(?im)^\s*bab\s+(?:i|1)\b")


def find_bibliography_start(raw_text: str) -> re.Match[str] | None:
    """Locate the true bibliography heading, skipping TOC mentions in front-matter."""
    matches = list(BIBLIOGRAPHY_HEADING_RE.finditer(raw_text))
    if not matches:
        return None
    min_offset = int(len(raw_text) * 0.25)
    if len(matches) == 1:
        only = matches[0]
        # Guard: a solitary 'Daftar Pustaka' inside early front-matter TOC (<25%)
        # followed later by BAB I / BAB 1 is a TOC entry, not the bibliography.
        if (
            len(raw_text) > 3000
            and only.start() < min_offset
            and _BODY_CHAPTER_RE.search(raw_text, only.end()) is not None
        ):
            return None
        return only
    body_matches = [m for m in matches if m.start() >= min_offset]
    return body_matches[-1] if body_matches else matches[-1]


def detect_document_zones(
    raw_text: str, tokens: list[WordToken]
) -> list[DocumentZone]:
    """Identify abstract, bibliography, quotes, and in-text citations."""
    if not tokens:
        return []
    zones: list[DocumentZone] = []
    starts = [t.char_start for t in tokens]
    ends = [t.char_end for t in tokens]

    valid_headings = [
        m
        for m in _SECTION_HEADING_RE.finditer(raw_text)
        if _is_valid_heading_title(m.group(1).strip())
    ]

    for idx, hm in enumerate(valid_headings):
        label_low = hm.group(1).strip().lower()
        if label_low in ("abstrak", "abstract"):
            a_start = hm.start()
            next_start = (
                valid_headings[idx + 1].start()
                if idx + 1 < len(valid_headings)
                else min(len(raw_text), hm.end() + 4500)
            )
            a_end = min(next_start, hm.end() + 4500)
            ts, te = char_span_to_token_range(
                tokens, a_start, a_end, _starts=starts, _ends=ends
            )
            if te > ts:
                zones.append(
                    DocumentZone(
                        zone_type="ABSTRACT",
                        char_start=a_start,
                        char_end=a_end,
                        token_start=ts,
                        token_end=te,
                        label=hm.group(1).strip(),
                    )
                )

    bib_match = find_bibliography_start(raw_text)
    if bib_match:
        b_start = bib_match.start()
        b_end = len(raw_text)
        ts, te = char_span_to_token_range(
            tokens, b_start, b_end, _starts=starts, _ends=ends
        )
        if te > ts:
            zones.append(
                DocumentZone(
                    zone_type="BIBLIOGRAPHY",
                    char_start=b_start,
                    char_end=b_end,
                    token_start=ts,
                    token_end=te,
                    label=bib_match.group(1).strip(),
                )
            )

    for qm in _QUOTE_RE.finditer(raw_text):
        ts, te = char_span_to_token_range(
            tokens, qm.start(), qm.end(), _starts=starts, _ends=ends
        )
        if te > ts:
            zones.append(
                DocumentZone(
                    zone_type="INLINE_QUOTE",
                    char_start=qm.start(),
                    char_end=qm.end(),
                    token_start=ts,
                    token_end=te,
                    label="Direct Quote",
                )
            )

    for bqm in _BLOCK_QUOTE_RE.finditer(raw_text):
        ts, te = char_span_to_token_range(
            tokens, bqm.start(), bqm.end(), _starts=starts, _ends=ends
        )
        if te > ts:
            zones.append(
                DocumentZone(
                    zone_type="INLINE_QUOTE",
                    char_start=bqm.start(),
                    char_end=bqm.end(),
                    token_start=ts,
                    token_end=te,
                    label="Block Quote",
                )
            )

    for cm in _CITATION_RE.finditer(raw_text):
        ts, te = char_span_to_token_range(
            tokens, cm.start(), cm.end(), _starts=starts, _ends=ends
        )
        if te > ts:
            zones.append(
                DocumentZone(
                    zone_type="INLINE_CITATION",
                    char_start=cm.start(),
                    char_end=cm.end(),
                    token_start=ts,
                    token_end=te,
                    label=cm.group(0),
                )
            )

    return zones


def extract_sections(raw_text: str) -> list[dict[str, object]]:
    """Split manuscript text into structured sections and paragraphs with offsets."""
    matches = [
        m
        for m in _SECTION_HEADING_RE.finditer(raw_text)
        if _is_valid_heading_title(m.group(1).strip())
    ]
    sections: list[dict[str, object]] = []

    if not matches:
        paras = _split_paragraphs_with_offsets(raw_text, 0)
        return [
            {
                "id": "sec-1",
                "title": "Isi Naskah",
                "char_start": 0,
                "char_end": len(raw_text),
                "paragraphs": paras,
            }
        ]

    if matches[0].start() > 0:
        preamble = raw_text[: matches[0].start()]
        if preamble.strip():
            sections.append(
                {
                    "id": "sec-0",
                    "title": "Pembuka",
                    "char_start": 0,
                    "char_end": matches[0].start(),
                    "paragraphs": _split_paragraphs_with_offsets(preamble, 0),
                }
            )

    for idx, hm in enumerate(matches):
        body_start = hm.end()
        body_end = (
            matches[idx + 1].start()
            if idx + 1 < len(matches)
            else len(raw_text)
        )
        body_slice = raw_text[body_start:body_end]
        sections.append(
            {
                "id": f"sec-{idx + 1}",
                "title": hm.group(1).strip(),
                "char_start": hm.start(),
                "char_end": body_end,
                "paragraphs": _split_paragraphs_with_offsets(
                    body_slice, body_start
                ),
            }
        )

    return sections


def _split_paragraphs_with_offsets(
    chunk: str, base_offset: int
) -> list[dict[str, object]]:
    paragraphs: list[dict[str, object]] = []
    pattern = r"(?:[^\n]+(?:\n(?!\s*\n)[^\n]+)*)"
    for idx, pm in enumerate(re.finditer(pattern, chunk)):
        text = pm.group(0)
        if not text.strip():
            continue
        paragraphs.append(
            {
                "id": f"p-{base_offset}-{idx}",
                "char_start": base_offset + pm.start(),
                "char_end": base_offset + pm.end(),
                "text": text,
            }
        )
    return paragraphs
