"""FR-18 Bidirectional in-text citation <-> bibliography consistency auditor."""

from __future__ import annotations

import re
from dataclasses import dataclass

from similarity_core.zoning import find_bibliography_start

from .extractor import ExtractedCitation

_PAREN_CITE_RE = re.compile(r"\(([^()\n]{4,140})\)")
_AUTHOR_YEAR_SEG_RE = re.compile(
    r"([^\W\d_][\w\-']{1,32})"
    r"(?:\s+(?:&|and|dan)\s+[^\W\d_][\w\-']{1,32}|\s+(?:et\s+al\.?|dkk\.?))?"
    r",?\s*((?:19|20)\d{2})[a-z]?"
)
_NARRATIVE_CITE_RE = re.compile(
    r"\b([^\W\d_][\w\-']{1,32})"
    r"(?:\s+(?:&|and|dan)\s+[^\W\d_][\w\-']{1,32}|\s+(?:et\s+al\.?|dkk\.?))?"
    r"\s*\(((?:19|20)\d{2})[a-z]?\)"
)
_IEEE_IN_TEXT_RE = re.compile(r"\[(\d{1,3}(?:\s*[-–,]\s*\d{1,3})*)\]")
_IEEE_REF_NUM_RE = re.compile(r"^\s*\[(\d{1,3})\]\s*")
_LEADING_INITIALS_RE = re.compile(
    r"^(?:\[\d{1,3}\]\s*|\d{1,3}\.\s*)?(?:[A-Z]\.\s*)+([^\W\d_][\w\-']{1,32})"
)
_FIRST_SURNAME_RE = re.compile(
    r"^\s*(?:\[\d{1,3}\]\s*|\d{1,3}\.\s*)?([^\W\d_][\w\-']{1,32})"
)
_NOISE_WORDS = frozenset(
    {
        "bab", "gambar", "tabel", "table", "figure", "fig", "persamaan",
        "lihat", "see", "tahun", "year", "versi", "version", "model",
        "sistem", "metode", "pendekatan", "skripsi", "jurnal", "jakarta",
        "bandung", "surabaya", "yogyakarta", "indonesia", "universitas",
        "dan", "and", "the", "for", "with", "from", "dari", "pada",
    }
)


@dataclass(frozen=True)
class CitationConsistencyReport:
    """Bidirectional consistency audit between body citations and bibliography."""

    in_text_citations_found: int
    bibliography_entries_found: int
    missing_in_bibliography: tuple[str, ...]
    uncited_in_body: tuple[str, ...]


def _extract_in_text_pairs(body_text: str) -> list[tuple[str, int, str]]:
    pairs: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int]] = set()

    for m in _PAREN_CITE_RE.finditer(body_text):
        inner = m.group(1)
        for seg in inner.split(";"):
            for am in _AUTHOR_YEAR_SEG_RE.finditer(seg):
                surname = am.group(1).strip()
                low = surname.lower()
                if not surname[0].isupper() or low in _NOISE_WORDS:
                    continue
                year = int(am.group(2))
                key = (low, year)
                if key not in seen:
                    seen.add(key)
                    pairs.append((low, year, f"{surname} ({year})"))

    for nm in _NARRATIVE_CITE_RE.finditer(body_text):
        surname = nm.group(1).strip()
        low = surname.lower()
        if not surname[0].isupper() or low in _NOISE_WORDS:
            continue
        year = int(nm.group(2))
        key = (low, year)
        if key not in seen:
            seen.add(key)
            pairs.append((low, year, f"{surname} ({year})"))

    return pairs


def _extract_ieee_numbers(body_text: str) -> set[int]:
    nums: set[int] = set()
    for m in _IEEE_IN_TEXT_RE.finditer(body_text):
        raw = m.group(1)
        for token in raw.split(","):
            t = token.strip()
            if "-" in t or "–" in t:
                parts = re.split(r"[-–]", t, maxsplit=1)
                if (
                    len(parts) == 2
                    and parts[0].strip().isdigit()
                    and parts[1].strip().isdigit()
                ):
                    lo, hi = int(parts[0].strip()), int(parts[1].strip())
                    if 1 <= lo <= hi <= 200 and (hi - lo) <= 30:
                        nums.update(range(lo, hi + 1))
            elif t.isdigit():
                val = int(t)
                if 1 <= val <= 200:
                    nums.add(val)
    return nums


def _extract_author_segment(ref: str) -> str:
    """Slice strictly the author prefix before `(YYYY)` or first title delimiter."""
    m_yr = re.search(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)", ref)
    if m_yr and m_yr.start() >= 3:
        return ref[: m_yr.start()]
    q_idx = ref.find('"')
    if q_idx >= 4:
        return ref[:q_idx]
    return ref[:60]


def _extract_lead_surname(ref: str) -> str:
    m_init = _LEADING_INITIALS_RE.match(ref)
    if m_init:
        return m_init.group(1).lower()
    m_first = _FIRST_SURNAME_RE.search(ref)
    return m_first.group(1).lower() if m_first else ""


def _near_surname_and_year(body_lower: str, surname: str, year: int | None) -> bool:
    for m in re.finditer(rf"\b{re.escape(surname)}\b", body_lower):
        if year is None:
            return True
        win_lo = max(0, m.start() - 40)
        win_hi = min(len(body_lower), m.end() + 60)
        if str(year) in body_lower[win_lo:win_hi]:
            return True
    return False


def audit_citation_consistency(
    raw_text: str,
    bib_citations: list[ExtractedCitation],
) -> CitationConsistencyReport:
    """Detect body citations absent from bibliography and uncited bib entries."""
    bib_match = find_bibliography_start(raw_text)
    body_text = raw_text[: bib_match.start()] if bib_match else raw_text
    body_lower = body_text.lower()

    in_text = _extract_in_text_pairs(body_text)
    ieee_body_nums = _extract_ieee_numbers(body_text)

    bib_surnames_by_year: set[tuple[str, int]] = set()
    bib_surnames_no_year: set[str] = set()
    bib_ieee_nums: set[int] = set()
    bib_heads: list[tuple[str, int | None, int | None, str]] = []

    for entry in bib_citations:
        ref = entry.raw_reference.strip()
        num_m = _IEEE_REF_NUM_RE.match(ref)
        ref_num = int(num_m.group(1)) if num_m else None
        if ref_num is not None:
            bib_ieee_nums.add(ref_num)

        author_seg = _extract_author_segment(ref).lower()
        author_words = {
            w
            for w in re.findall(r"[^\W\d_][\w\-']{1,32}", author_seg)
            if w not in _NOISE_WORDS
        }
        lead_surname = _extract_lead_surname(ref)
        if lead_surname and lead_surname not in _NOISE_WORDS:
            author_words.add(lead_surname)

        for w in author_words:
            if entry.claimed_year is not None:
                bib_surnames_by_year.add((w, entry.claimed_year))
            else:
                bib_surnames_no_year.add(w)

        bib_heads.append((lead_surname, entry.claimed_year, ref_num, ref[:110]))

    missing_in_bib: list[str] = []
    for low_name, year, display in in_text:
        if (low_name, year) in bib_surnames_by_year:
            continue
        if low_name in bib_surnames_no_year:
            continue
        missing_in_bib.append(display)
        if len(missing_in_bib) >= 30:
            break

    if bib_ieee_nums:
        for num in sorted(ieee_body_nums):
            if num not in bib_ieee_nums and len(missing_in_bib) < 30:
                missing_in_bib.append(f"[{num}]")

    cited_pairs = {(low, yr) for low, yr, _ in in_text}
    cited_surnames = {low for low, _, _ in in_text}
    uncited_in_body: list[str] = []
    for lead_surname, claimed_year, ref_num, short_ref in bib_heads:
        if ref_num is not None and ref_num in ieee_body_nums:
            continue
        if not lead_surname or lead_surname in _NOISE_WORDS:
            continue
        if claimed_year is not None and (lead_surname, claimed_year) in cited_pairs:
            continue
        if claimed_year is None and lead_surname in cited_surnames:
            continue
        if _near_surname_and_year(body_lower, lead_surname, claimed_year):
            continue
        uncited_in_body.append(short_ref)
        if len(uncited_in_body) >= 30:
            break

    total_in_text = len(in_text) + (len(ieee_body_nums) if bib_ieee_nums else 0)
    return CitationConsistencyReport(
        in_text_citations_found=total_in_text,
        bibliography_entries_found=len(bib_citations),
        missing_in_bibliography=tuple(missing_in_bib),
        uncited_in_body=tuple(uncited_in_body),
    )
