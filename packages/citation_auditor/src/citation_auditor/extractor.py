"""Reference & DOI extractor from manuscript bibliography section."""

from __future__ import annotations

import re
from dataclasses import dataclass

from similarity_core.zoning import find_bibliography_start

MAX_EXTRACTED_CITATIONS = 60

_APPENDIX_HEADING_RE = re.compile(
    r"(?im)^\s*(lampiran|appendix|appendices|biodata\s+penulis|riwayat\s+hidup)\b"
)
_NEW_REF_START_RE = re.compile(
    r"^(?:\[\d{1,3}\]\s*|\d{1,3}\.\s+[A-Z]|"
    r"[^\W\d_][\w\-']{1,32},\s+[A-Z]\.|"
    r"[^\W\d_][\w\-']{1,32}\s+\((?:19|20)\d{2}[a-z]?\))"
)
_DOI_RE = re.compile(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)")
_PAREN_YEAR_RE = re.compile(r"\(\s*((?:19|20)\d{2})[a-z]?\s*\)")
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_URL_OR_DOI_RE = re.compile(r"https?://\S+|10\.\d{4,9}/\S+")
_PAGE_RANGE_RE = re.compile(r"\bpp?\.?\s*\d{1,5}\s*[-–—]\s*\d{1,5}\b", re.IGNORECASE)


@dataclass(frozen=True)
class ExtractedCitation:
    """Single bibliographic reference parsed from the manuscript."""

    raw_reference: str
    doi: str | None
    claimed_year: int | None


def _clean_doi(raw_doi: str) -> str:
    doi = raw_doi.rstrip(".,;:")
    while doi.endswith(")") and doi.count(")") > doi.count("("):
        doi = doi[:-1].rstrip(".,;:")
    return doi


def _extract_publication_year(text: str) -> int | None:
    cleaned = _URL_OR_DOI_RE.sub(" ", text)
    cleaned = _PAGE_RANGE_RE.sub(" ", cleaned)
    pm = _PAREN_YEAR_RE.search(cleaned)
    if pm:
        return int(pm.group(1))
    years = _YEAR_RE.findall(cleaned)
    return int(years[-1]) if years else None


def _reconstruct_reference_entries(bib_text: str) -> list[str]:
    """Merge multi-line wrapped PDF bibliography lines into complete entries."""
    entries: list[str] = []
    current_parts: list[str] = []

    def _flush() -> None:
        if not current_parts:
            return
        merged = " ".join(current_parts).strip()
        current_parts.clear()
        if len(merged) >= 25:
            entries.append(merged)

    for raw_line in bib_text.splitlines():
        line = raw_line.strip()
        if not line:
            _flush()
            continue
        if current_parts and _NEW_REF_START_RE.match(line):
            _flush()
            current_parts.append(line)
            continue
        if (
            current_parts
            and len(line) >= 25
            and not current_parts[-1].endswith(("-", ",", ";", ":"))
            and re.match(r"^[A-Z][A-Za-z\-']{2,},\s+[A-Z]", line)
        ):
            _flush()
        current_parts.append(line)

    _flush()
    return entries


def extract_citations_from_text(raw_text: str) -> list[ExtractedCitation]:
    """Extract references and DOIs from bibliography (or full-text fallback)."""
    bib_match = find_bibliography_start(raw_text)
    target = raw_text[bib_match.end() :] if bib_match else ""
    if target:
        app_match = _APPENDIX_HEADING_RE.search(target)
        if app_match:
            target = target[: app_match.start()]

    entries: list[ExtractedCitation] = []
    if target.strip():
        merged_refs = _reconstruct_reference_entries(target)
        for line in merged_refs[:MAX_EXTRACTED_CITATIONS]:
            doi_m = _DOI_RE.search(line)
            doi = _clean_doi(doi_m.group(1)) if doi_m else None
            yr = _extract_publication_year(line)
            entries.append(
                ExtractedCitation(raw_reference=line, doi=doi, claimed_year=yr)
            )
    else:
        seen: set[str] = set()
        for dm in _DOI_RE.finditer(raw_text):
            if len(entries) >= MAX_EXTRACTED_CITATIONS:
                break
            doi = _clean_doi(dm.group(1))
            doi_key = doi.lower()
            if not doi or doi_key in seen:
                continue
            seen.add(doi_key)
            start = max(0, dm.start() - 120)
            end = min(len(raw_text), dm.end() + 60)
            snippet = raw_text[start:end].replace("\n", " ").strip()
            yr = _extract_publication_year(snippet)
            entries.append(
                ExtractedCitation(
                    raw_reference=snippet,
                    doi=doi,
                    claimed_year=yr,
                )
            )

    return entries
