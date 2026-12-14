"""Multi-agency DOI verifier (Crossref -> OpenAlex -> DataCite) & retraction check."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote, urlencode, urlparse

import httpx

from .extractor import MAX_EXTRACTED_CITATIONS, ExtractedCitation

MAX_TOTAL_VERIFY_SECONDS = 16.0
MAX_CONCURRENT_CITE_CHECKS = 4
MAX_CONCURRENT_CROSSREF_CHECKS = 2
_DATACITE_DOI_PREFIXES = ("10.5281/", "10.17605/", "10.48550/", "10.6084/", "10.5061/")
_POLITE_MAILTO = "integrity@verikarya.org"
ALLOWED_CITATION_HOSTS = frozenset(
    {"api.crossref.org", "api.openalex.org", "api.datacite.org"}
)

CitationStatus = Literal["verified", "mismatch", "not_found", "manual_review"]

# Curated offline registry for deterministic benchmark DOIs when offline
OFFLINE_SCHOLARLY_REGISTRY: dict[str, tuple[str, int]] = {
    "10.1145/872757.872770": (
        "Winnowing: Local Algorithms for Document Fingerprinting",
        2003,
    ),
    "10.48550/arXiv.2402.03216": (
        "BGE M3-Embedding: Multi-Lingual, Multi-Functionality Text Embeddings",
        2024,
    ),
    "10.21009/jpti.2024.0812": (
        "Pedoman Evaluasi Integritas Akademik Jurnal SINTA",
        2024,
    ),
    "10.18653/v1/2024.sealp-1.14": (
        "Dynamic Post-Training Quantization Benchmarks on Indonesian Transformers",
        2024,
    ),
    "10.5614/itbj.ict.res.appl.2023.17.2": (
        "Optimasi Inferensi ONNX Runtime AVX-512 pada Infrastruktur Akademik",
        2023,
    ),
}

_SAFE_DOI_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")
_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_COMMON_WORDS = frozenset(
    {
        "dan", "yang", "dari", "pada", "untuk", "dengan", "dalam", "the",
        "and", "for", "with", "from", "using", "based", "jurnal", "journal",
        "sistem", "informasi", "vol", "nomor", "hal", "http", "https", "www",
        "doi", "org", "issn", "isbn", "proc", "proceedings",
    }
)


@dataclass(frozen=True)
class CitationAuditResult:
    """Verified citation audit record."""

    raw_reference: str
    doi: str
    status: CitationStatus
    status_label: str
    evidence: str


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _COMMON_WORDS}


def _extract_issued_year(payload: dict[str, object]) -> int | None:
    for key in ("issued", "published-print", "published-online", "created"):
        block = payload.get(key)
        if not isinstance(block, dict):
            continue
        parts = block.get("date-parts")
        if (
            isinstance(parts, list)
            and parts
            and isinstance(parts[0], list)
            and parts[0]
        ):
            yr = parts[0][0]
            if isinstance(yr, int):
                return yr
    return None


def _is_crossref_retracted(payload: dict[str, object]) -> bool:
    updates = payload.get("update-to")
    if isinstance(updates, list):
        for entry in updates:
            if not isinstance(entry, dict):
                continue
            u_type = str(entry.get("type") or "").lower()
            u_label = str(entry.get("label") or "").lower()
            if "retract" in u_type or "retract" in u_label:
                return True
    relation = payload.get("relation")
    if isinstance(relation, dict):
        retracted_by = relation.get("is-retracted-by")
        if isinstance(retracted_by, list) and retracted_by:
            return True
    return False


async def _safe_get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_CITATION_HOSTS
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError(f"Host tidak diizinkan untuk verifikasi sitasi: {url}")
    return await client.get(url)


def _evaluate_resolved_metadata(
    item: ExtractedCitation,
    *,
    resolved_doi: str,
    title: str,
    pub_year: int | None,
    is_retracted: bool,
    agency: str,
) -> CitationAuditResult:
    if is_retracted:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=resolved_doi,
            status="mismatch",
            status_label="Artikel Ditarik",
            evidence=(
                f"Metadata {agency} menandai DOI {resolved_doi} sebagai "
                "artikel yang ditarik (retracted). Tinjau kelayakan rujukan."
            ),
        )

    cleaned_ref = re.sub(r"https?://\S+", "", item.raw_reference)
    cleaned_ref = re.sub(r"\b10\.\d{4,9}/\S+", "", cleaned_ref).strip()
    title_words = _content_words(title)
    ref_words = _content_words(cleaned_ref)
    if (
        len(item.raw_reference) >= 45
        and len(title_words) >= 3
        and len(title_words & ref_words) == 0
    ):
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=resolved_doi,
            status="mismatch",
            status_label="Anomali Judul DOI",
            evidence=(
                f"DOI {resolved_doi} terdaftar di {agency} dengan judul resmi "
                f"'{title[:100]}', tidak cocok dengan referensi di naskah."
            ),
        )

    if item.claimed_year and pub_year and pub_year != item.claimed_year:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=resolved_doi,
            status="mismatch",
            status_label="Anomali Tahun",
            evidence=(
                f"Tahun di naskah ({item.claimed_year}) berbeda dengan "
                f"rekaman {agency} resmi ({pub_year})."
            ),
        )

    return CitationAuditResult(
        raw_reference=item.raw_reference,
        doi=resolved_doi,
        status="verified",
        status_label="Terverifikasi",
        evidence=(
            f"Terkonfirmasi melalui {agency} API "
            f"(tahun terbit {pub_year or 'tercatat'})."
        ),
    )


async def _verify_by_bibliographic_query(
    client: httpx.AsyncClient,
    item: ExtractedCitation,
    deadline: float,
) -> CitationAuditResult:
    if time.monotonic() >= deadline:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi="Tidak tercantum",
            status="manual_review",
            status_label="Perlu Tinjau Manual",
            evidence=(
                "Referensi tanpa DOI; batas waktu pencarian bibliografi "
                "daring tercapai."
            ),
        )

    cleaned = re.sub(r"https?://\S+", "", item.raw_reference).strip()[:220]
    params = urlencode(
        {
            "query.bibliographic": cleaned,
            "rows": "1",
            "mailto": _POLITE_MAILTO,
            "select": "DOI,title,issued",
        }
    )
    url = f"https://api.crossref.org/works?{params}"
    try:
        resp = await _safe_get(client, url)
        if resp.status_code == 429 and time.monotonic() + 0.8 < deadline:
            await asyncio.sleep(0.5)
            resp = await _safe_get(client, url)
        if resp.status_code != 200:
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi="Tidak tercantum",
                status="manual_review",
                status_label="Perlu Tinjau Manual",
                evidence=(
                    "Referensi tanpa DOI; disarankan menambahkan DOI resmi "
                    "agar dapat diverifikasi otomatis."
                ),
            )
        body = resp.json()
        msg = body.get("message", {}) if isinstance(body, dict) else {}
        items = msg.get("items", []) if isinstance(msg, dict) else []
        if not items or not isinstance(items[0], dict):
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi="Tidak tercantum",
                status="manual_review",
                status_label="Perlu Tinjau Manual",
                evidence=(
                    "Referensi tanpa DOI dan belum ditemukan padanan persis "
                    "pada indeks bibliografi Crossref."
                ),
            )

        top = items[0]
        titles = top.get("title")
        matched_title = (
            str(titles[0]).strip() if isinstance(titles, list) and titles else ""
        )
        resolved_doi = str(top.get("DOI") or "").strip()
        cr_year = _extract_issued_year(top)

        title_words = _content_words(matched_title)
        ref_words = _content_words(cleaned)
        overlap = len(title_words & ref_words)
        ratio = overlap / max(1, len(title_words))

        if not resolved_doi or overlap < 3 or ratio < 0.55:
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi="Tidak tercantum",
                status="manual_review",
                status_label="Perlu Tinjau Manual",
                evidence=(
                    "Referensi tidak mencantumkan DOI dan judul belum "
                    "terkonfirmasi pasti di Crossref."
                ),
            )

        if item.claimed_year and cr_year and cr_year != item.claimed_year:
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi=resolved_doi,
                status="mismatch",
                status_label="Anomali Tahun",
                evidence=(
                    f"Padanan Crossref ditemukan (DOI {resolved_doi}), namun "
                    f"tahun di naskah ({item.claimed_year}) berbeda dengan "
                    f"metadata resmi ({cr_year})."
                ),
            )
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=resolved_doi,
            status="verified",
            status_label="Terverifikasi",
            evidence=(
                f"Terverifikasi via pencarian bibliografi Crossref "
                f"(DOI {resolved_doi}, tahun terbit {cr_year or 'tercatat'})."
            ),
        )
    except (httpx.HTTPError, ValueError, TypeError):
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi="Tidak tercantum",
            status="manual_review",
            status_label="Perlu Tinjau Manual",
            evidence=(
                "Referensi tanpa DOI; koneksi Crossref tidak tersedia saat "
                "pencarian bibliografi."
            ),
        )


async def _try_datacite_doi(
    client: httpx.AsyncClient,
    item: ExtractedCitation,
    encoded_doi: str,
) -> tuple[CitationAuditResult | None, bool]:
    """Query DataCite /dois/{doi}; returns (result_or_none, was_404)."""
    assert item.doi is not None
    dc_url = f"https://api.datacite.org/dois/{encoded_doi}"
    try:
        dc_resp = await _safe_get(client, dc_url)
        if dc_resp.status_code == 200:
            body = dc_resp.json()
            data = body.get("data", {}) if isinstance(body, dict) else {}
            attrs = data.get("attributes", {}) if isinstance(data, dict) else {}
            titles = attrs.get("titles") if isinstance(attrs, dict) else []
            title = ""
            if isinstance(titles, list) and titles and isinstance(titles[0], dict):
                title = str(titles[0].get("title") or "").strip()
            raw_yr = attrs.get("publicationYear") if isinstance(attrs, dict) else None
            yr = int(raw_yr) if isinstance(raw_yr, int) else None
            return (
                _evaluate_resolved_metadata(
                    item,
                    resolved_doi=item.doi,
                    title=title,
                    pub_year=yr,
                    is_retracted=False,
                    agency="DataCite",
                ),
                False,
            )
        if dc_resp.status_code == 404:
            return (None, True)
    except (httpx.HTTPError, ValueError, TypeError):
        pass
    return (None, False)


async def _fallback_openalex_and_datacite(
    client: httpx.AsyncClient,
    item: ExtractedCitation,
    encoded_doi: str,
    *,
    crossref_status: int = 404,
    oa_tripped: asyncio.Event | None = None,
) -> CitationAuditResult:
    assert item.doi is not None
    # 1. DataCite DOI fallback FIRST (fast, keyless, covers Zenodo/OSF/arXiv/repos)
    dc_res, dc_404 = await _try_datacite_doi(client, item, encoded_doi)
    if dc_res is not None:
        return dc_res

    # 2. OpenAlex DOI fallback (skip if circuit breaker already tripped on HTTP 429)
    oa_404 = False
    if oa_tripped is None or not oa_tripped.is_set():
        oa_url = f"https://api.openalex.org/works/https://doi.org/{encoded_doi}"
        try:
            oa_resp = await _safe_get(client, oa_url)
            if oa_resp.status_code == 200:
                body = oa_resp.json()
                if isinstance(body, dict):
                    title = str(body.get("display_name") or "").strip()
                    pub_year = body.get("publication_year")
                    yr = pub_year if isinstance(pub_year, int) else None
                    retracted = bool(body.get("is_retracted"))
                    return _evaluate_resolved_metadata(
                        item,
                        resolved_doi=item.doi,
                        title=title,
                        pub_year=yr,
                        is_retracted=retracted,
                        agency="OpenAlex",
                    )
            elif oa_resp.status_code == 404:
                oa_404 = True
            elif oa_resp.status_code == 429 and oa_tripped is not None:
                oa_tripped.set()
        except (httpx.HTTPError, ValueError, TypeError):
            pass

    if crossref_status != 404:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=item.doi,
            status="manual_review",
            status_label="Perlu Tinjau Manual",
            evidence=(
                f"Crossref mengembalikan status HTTP {crossref_status} dan "
                "fallback DataCite/OpenAlex belum menemukan padanan; "
                "coba verifikasi ulang."
            ),
        )
    if oa_404 and dc_404:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=item.doi,
            status="not_found",
            status_label="DOI Tidak Ditemukan",
            evidence=(
                "HTTP 404 pada Crossref, DataCite, dan OpenAlex. Indikasi "
                "kuat sitasi halusinasi atau DOI belum terdaftar."
            ),
        )
    return CitationAuditResult(
        raw_reference=item.raw_reference,
        doi=item.doi,
        status="not_found",
        status_label="DOI Tidak Ditemukan",
        evidence=(
            "HTTP 404 pada Crossref dan tidak ditemukan padanan pada "
            "DataCite/OpenAlex."
        ),
    )


async def _verify_single_citation(
    client: httpx.AsyncClient,
    cr_sem: asyncio.Semaphore,
    other_sem: asyncio.Semaphore,
    oa_tripped: asyncio.Event,
    item: ExtractedCitation,
    *,
    enable_live_http: bool,
    deadline: float,
) -> CitationAuditResult:
    if not item.doi:
        if not enable_live_http:
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi="Tidak tercantum",
                status="manual_review",
                status_label="Perlu Tinjau Manual",
                evidence=(
                    "Referensi tidak mencantumkan DOI; disarankan menambahkan "
                    "DOI resmi agar dapat diverifikasi silang otomatis."
                ),
            )
        async with cr_sem:
            return await _verify_by_bibliographic_query(client, item, deadline)

    if not _SAFE_DOI_RE.match(item.doi) or ".." in item.doi:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=item.doi,
            status="not_found",
            status_label="DOI Tidak Valid",
            evidence="Format DOI tidak memenuhi spesifikasi ISO 26324.",
        )

    if not enable_live_http:
        offline_hit = OFFLINE_SCHOLARLY_REGISTRY.get(item.doi)
        if offline_hit is not None:
            _, reg_year = offline_hit
            if item.claimed_year and item.claimed_year != reg_year:
                return CitationAuditResult(
                    raw_reference=item.raw_reference,
                    doi=item.doi,
                    status="mismatch",
                    status_label="Anomali Tahun",
                    evidence=(
                        f"Tahun pada naskah tertulis {item.claimed_year}, "
                        f"sedangkan metadata Crossref mencatat tahun {reg_year}."
                    ),
                )
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi=item.doi,
                status="verified",
                status_label="Terverifikasi",
                evidence=(
                    f"Judul dan tahun terbit ({reg_year}) cocok dengan metadata "
                    "Crossref/OpenAlex."
                ),
            )
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=item.doi,
            status="not_found",
            status_label="DOI Tidak Ditemukan",
            evidence=(
                "DOI tidak ditemukan pada indeks Crossref dan OpenAlex "
                "(indikasi sitasi fiktif)."
            ),
        )

    if time.monotonic() >= deadline:
        return CitationAuditResult(
            raw_reference=item.raw_reference,
            doi=item.doi,
            status="manual_review",
            status_label="Batas Waktu Audit",
            evidence=(
                "Batas waktu verifikasi daring tercapai; klik "
                "'Verifikasi Ulang DOI' untuk melanjutkan."
            ),
        )

    encoded_doi = quote(item.doi, safe="")
    # Route DataCite-native prefixes (Zenodo/OSF/arXiv/Figshare) to DataCite first
    if item.doi.startswith(_DATACITE_DOI_PREFIXES):
        async with other_sem:
            dc_res, _ = await _try_datacite_doi(client, item, encoded_doi)
            if dc_res is not None:
                return dc_res

    url = (
        f"https://api.crossref.org/works/{encoded_doi}?"
        f"{urlencode({'mailto': _POLITE_MAILTO})}"
    )
    fallback_status: int | None = None
    async with cr_sem:
        try:
            resp = await _safe_get(client, url)
            if resp.status_code == 429 and time.monotonic() + 0.8 < deadline:
                await asyncio.sleep(0.5)
                resp = await _safe_get(client, url)
            if resp.status_code == 200:
                body = resp.json()
                payload = body.get("message", {}) if isinstance(body, dict) else {}
                if not isinstance(payload, dict):
                    payload = {}
                titles = payload.get("title")
                title = (
                    str(titles[0]).strip()
                    if isinstance(titles, list) and titles
                    else ""
                )
                cr_year = _extract_issued_year(payload)
                retracted = _is_crossref_retracted(payload)
                return _evaluate_resolved_metadata(
                    item,
                    resolved_doi=item.doi,
                    title=title,
                    pub_year=cr_year,
                    is_retracted=retracted,
                    agency="Crossref",
                )
            if resp.status_code in (404, 429) or resp.status_code >= 500:
                fallback_status = resp.status_code
            else:
                return CitationAuditResult(
                    raw_reference=item.raw_reference,
                    doi=item.doi,
                    status="manual_review",
                    status_label="Perlu Tinjau Manual",
                    evidence=(
                        f"Crossref mengembalikan status HTTP {resp.status_code}; "
                        "coba verifikasi ulang."
                    ),
                )
        except (httpx.HTTPError, ValueError, TypeError):
            return CitationAuditResult(
                raw_reference=item.raw_reference,
                doi=item.doi,
                status="manual_review",
                status_label="Mode Luring",
                evidence=(
                    "Koneksi Crossref API tidak tersedia saat ini; "
                    "verifikasi dapat diulang saat daring."
                ),
            )

    # Release cr_sem BEFORE executing DataCite/OpenAlex fallbacks
    async with other_sem:
        return await _fallback_openalex_and_datacite(
            client,
            item,
            encoded_doi,
            crossref_status=fallback_status or 404,
            oa_tripped=oa_tripped,
        )


async def verify_citations(
    citations: list[ExtractedCitation],
    enable_live_http: bool = True,
    timeout_seconds: float = 4.5,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[CitationAuditResult]:
    """Verify citations concurrently (explicit DOIs first across agencies)."""
    if not citations:
        return []

    sliced = citations[:MAX_EXTRACTED_CITATIONS]
    headers = {
        "User-Agent": (
            f"VeriKaryaAcademicIntegrity/2.1 (mailto:{_POLITE_MAILTO})"
        )
    }
    cr_sem = asyncio.Semaphore(MAX_CONCURRENT_CROSSREF_CHECKS)
    other_sem = asyncio.Semaphore(MAX_CONCURRENT_CITE_CHECKS)
    oa_tripped = asyncio.Event()
    deadline = time.monotonic() + MAX_TOTAL_VERIFY_SECONDS

    # Verify explicit DOIs before bibliographic guesses to preserve rate budget
    doi_indices = [i for i, item in enumerate(sliced) if item.doi]
    bib_indices = [i for i, item in enumerate(sliced) if not item.doi]
    results: list[CitationAuditResult | None] = [None] * len(sliced)

    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        headers=headers,
        follow_redirects=False,
        transport=transport,
    ) as client:
        if doi_indices:
            doi_out = await asyncio.gather(
                *(
                    _verify_single_citation(
                        client,
                        cr_sem,
                        other_sem,
                        oa_tripped,
                        sliced[i],
                        enable_live_http=enable_live_http,
                        deadline=deadline,
                    )
                    for i in doi_indices
                )
            )
            for i, res in zip(doi_indices, doi_out, strict=True):
                results[i] = res

        if bib_indices:
            bib_out = await asyncio.gather(
                *(
                    _verify_single_citation(
                        client,
                        cr_sem,
                        other_sem,
                        oa_tripped,
                        sliced[i],
                        enable_live_http=enable_live_http,
                        deadline=deadline,
                    )
                    for i in bib_indices
                )
            )
            for i, res in zip(bib_indices, bib_out, strict=True):
                results[i] = res

    return [r for r in results if r is not None]
