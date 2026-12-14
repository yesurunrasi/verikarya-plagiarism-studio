"""Stage 1B/1C SSRF-safe Open-Access PDF & Web HTML hydrator v2 with L1+L2 DB cache."""

from __future__ import annotations

import asyncio
import hashlib
import html
import io
import logging
import threading
import time
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura
from pypdf import PdfReader
from similarity_core.models import CorpusCandidate
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import validate_outbound_url_async
from .models import HydrationCacheRow

logger = logging.getLogger(__name__)

MAX_HYDRATE_CANDIDATES = 64
MAX_HYDRATE_CONCURRENCY = 10
MAX_HYDRATE_SECONDS = 40.0
MAX_HTML_CANDIDATES = 32
MAX_HTML_CONCURRENCY = 8
MAX_HTML_SECONDS = 20.0
MAX_REDIRECTS = 3
MAX_PDF_BYTES = 8_000_000
MAX_HTML_BYTES = 2_000_000
MAX_HYDRATE_PAGES = 80
MAX_HYDRATE_CHARS = 180_000
MAX_CACHE_ENTRIES = 256
PDF_CACHE_TTL_DAYS = 14
HTML_CACHE_TTL_HOURS = 24

_PREFERRED_OA_HINTS = (
    ".ac.id",
    ".or.id",
    "ejournal.",
    "ojs.",
    "jurnal.",
    "journal.",
    "repository.",
    "eprints.",
    "digilib.",
    "dspace.",
    "kc.",
    "neliti.",
)
_SKIP_HTML_DOMAINS = frozenset(
    {
        "doi.org",
        "dx.doi.org",
        "openalex.org",
        "id.wikipedia.org",
        "en.wikipedia.org",
        "api.openalex.org",
        "api.crossref.org",
        "europepmc.org",
    }
)

_HYDRATION_CACHE: OrderedDict[str, str] = OrderedDict()
_CACHE_LOCK = threading.Lock()


def clear_hydration_cache() -> None:
    """Clear bounded L1 RAM LRU hydration cache (used by tests & maintenance)."""
    with _CACHE_LOCK:
        _HYDRATION_CACHE.clear()


def _url_sha256(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _cache_get(url: str) -> str | None:
    with _CACHE_LOCK:
        hit = _HYDRATION_CACHE.get(url)
        if hit is not None:
            _HYDRATION_CACHE.move_to_end(url)
        return hit


def _cache_put(url: str, text: str) -> None:
    with _CACHE_LOCK:
        _HYDRATION_CACHE[url] = text[:MAX_HYDRATE_CHARS]
        _HYDRATION_CACHE.move_to_end(url)
        while len(_HYDRATION_CACHE) > MAX_CACHE_ENTRIES:
            _HYDRATION_CACHE.popitem(last=False)


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def _db_cache_bulk_get(
    db_session: AsyncSession | None, keys: list[str]
) -> dict[str, tuple[str, str | None]]:
    """Batch-read non-expired L2 hydration_cache rows before concurrent I/O."""
    if db_session is None or not keys:
        return {}
    hash_to_key = {_url_sha256(k): k for k in keys}
    try:
        stmt = select(HydrationCacheRow).where(
            HydrationCacheRow.url_sha256.in_(list(hash_to_key.keys()))
        )
        rows = (await db_session.execute(stmt)).scalars().all()
    except Exception as exc:
        logger.debug("Hydration DB cache read skipped: %s", exc)
        return {}

    now = datetime.now(UTC)
    hits: dict[str, tuple[str, str | None]] = {}
    for row in rows:
        if _normalize_utc(row.expires_at) <= now:
            continue
        orig_key = hash_to_key.get(row.url_sha256)
        if orig_key and row.extracted_text:
            hits[orig_key] = (row.extracted_text, row.discovered_pdf_url)
            _cache_put(orig_key, row.extracted_text)
    return hits


async def _db_cache_bulk_put(
    db_session: AsyncSession | None,
    entries: list[tuple[str, str, str, str, str, str | None, timedelta]],
) -> None:
    """Batch-upsert L2 hydration_cache entries after concurrent I/O completes.

    Each tuple: (cache_key, canonical_url, content_type, title, text, discovered_pdf, ttl)
    """
    if db_session is None or not entries:
        return
    now = datetime.now(UTC)
    try:
        hashes = [_url_sha256(e[0]) for e in entries]
        existing_rows = (
            await db_session.execute(
                select(HydrationCacheRow).where(
                    HydrationCacheRow.url_sha256.in_(hashes)
                )
            )
        ).scalars().all()
        by_hash = {r.url_sha256: r for r in existing_rows}

        for key, canonical, ctype, title, text_val, disc_pdf, ttl in entries:
            h = _url_sha256(key)
            dom = (urlparse(canonical).hostname or "web").lower()
            clipped = text_val[:MAX_HYDRATE_CHARS]
            wc = len(clipped.split())
            exp = now + ttl
            existing = by_hash.get(h)
            if existing is not None:
                existing.extracted_text = clipped
                existing.extracted_title = title[:500]
                existing.word_count = wc
                existing.discovered_pdf_url = disc_pdf
                existing.fetched_at = now
                existing.expires_at = exp
            else:
                row = HydrationCacheRow(
                    url_sha256=h,
                    canonical_url=canonical,
                    domain=dom,
                    content_type=ctype[:32],
                    extracted_title=title[:500],
                    extracted_text=clipped,
                    word_count=wc,
                    discovered_pdf_url=disc_pdf,
                    fetched_at=now,
                    expires_at=exp,
                )
                db_session.add(row)
                by_hash[h] = row
        await db_session.commit()
    except Exception as exc:
        logger.debug("Hydration DB cache write skipped: %s", exc)
        try:
            await db_session.rollback()
        except Exception as rb_exc:
            logger.debug("Hydration DB rollback skipped: %s", rb_exc)


class _SafeArticleHtmlExtractor(HTMLParser):
    """Strip scripts/styles/navigation, capture meta citation_pdf_url, and extract prose."""

    _SKIP_TAGS = frozenset(
        {
            "script",
            "style",
            "noscript",
            "svg",
            "nav",
            "footer",
            "header",
            "aside",
            "form",
            "iframe",
            "template",
        }
    )
    _BLOCK_TAGS = frozenset(
        {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "br"}
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._chunks: list[str] = []
        self.citation_pdf_url: str | None = None

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        low = tag.lower()
        if low == "meta" and self.citation_pdf_url is None:
            attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
            m_name = attr_map.get("name", "").lower()
            if m_name in ("citation_pdf_url", "eprints.document_url"):
                content = attr_map.get("content", "")
                if content:
                    self.citation_pdf_url = content
        elif low == "link" and self.citation_pdf_url is None:
            attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
            if (
                attr_map.get("rel", "").lower() == "alternate"
                and "application/pdf" in attr_map.get("type", "").lower()
            ):
                href = attr_map.get("href", "")
                if href:
                    self.citation_pdf_url = href

        if low in self._SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0 and low in self._BLOCK_TAGS:
            self._chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif self._skip_depth == 0 and low in self._BLOCK_TAGS:
            self._chunks.append(" ")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data:
            self._chunks.append(data)

    def get_text(self) -> str:
        joined = html.unescape("".join(self._chunks))
        return " ".join(joined.split())[:MAX_HYDRATE_CHARS]


def _extract_html_and_meta_sync(
    raw_bytes: bytes, page_url: str
) -> tuple[str, str | None]:
    """Decode HTML bytes safely, extract prose via Trafilatura (no network!), & PDF meta."""
    try:
        decoded = raw_bytes.decode("utf-8", errors="replace")
        parser = _SafeArticleHtmlExtractor()
        parser.feed(decoded)
        parser.close()
        fallback_prose = parser.get_text()

        discovered_pdf: str | None = None
        if parser.citation_pdf_url:
            resolved = urljoin(page_url, parser.citation_pdf_url)
            if resolved.startswith("https://"):
                discovered_pdf = resolved

        # Strictly offline trafilatura.extract() — NEVER call trafilatura.fetch_url()!
        trafilatura_prose = ""
        try:
            extracted = trafilatura.extract(
                decoded,
                include_comments=False,
                include_tables=True,
                favor_recall=True,
            )
            if extracted:
                trafilatura_prose = " ".join(extracted.split())[:MAX_HYDRATE_CHARS]
        except Exception as exc:
            logger.debug("Trafilatura extraction fallback triggered: %s", exc)

        best_prose = (
            trafilatura_prose
            if len(trafilatura_prose) >= len(fallback_prose) * 0.6
            and len(trafilatura_prose.split()) >= 20
            else fallback_prose
        )
        return (best_prose, discovered_pdf)
    except Exception as exc:
        logger.debug("HTML extraction skipped due to parse error: %s", exc)
        return ("", None)


def _extract_html_text_sync(raw_bytes: bytes) -> str:
    """Backward-compatible wrapper returning clean article prose from HTML bytes."""
    prose, _ = _extract_html_and_meta_sync(raw_bytes, "https://example.org/")
    return prose


def _extract_pdf_text_sync(pdf_bytes: bytes) -> str:
    """Extract clean plain text from an open-access PDF via BSD-licensed pypdf."""
    if not pdf_bytes.startswith(b"%PDF-"):
        return ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if reader.is_encrypted:
            return ""
        chunks: list[str] = []
        char_total = 0
        for page in reader.pages[:MAX_HYDRATE_PAGES]:
            txt = (page.extract_text() or "").strip()
            if not txt:
                continue
            chunks.append(txt)
            char_total += len(txt)
            if char_total >= MAX_HYDRATE_CHARS:
                break
        combined = " ".join("\n".join(chunks).split())
        return combined[:MAX_HYDRATE_CHARS]
    except Exception as exc:
        logger.debug("OA PDF extraction skipped due to parse error: %s", exc)
        return ""


async def _download_pdf_ssrf_safe(
    client: httpx.AsyncClient,
    initial_url: str,
    deadline: float,
    *,
    max_pdf_bytes: int = MAX_PDF_BYTES,
) -> bytes | None:
    """Download an open-access PDF enforcing per-hop SSRF validation & byte cap."""
    current_url = initial_url
    for _ in range(MAX_REDIRECTS + 1):
        if time.monotonic() >= deadline:
            return None
        try:
            await validate_outbound_url_async(current_url, allowed_hosts=None)
        except ValueError:
            return None

        try:
            async with client.stream("GET", current_url) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location", "").strip()
                    if not location:
                        return None
                    current_url = urljoin(current_url, location)
                    continue

                if resp.status_code != 200:
                    return None

                raw_len = resp.headers.get("content-length", "").strip()
                if raw_len.isdigit() and int(raw_len) > max_pdf_bytes:
                    return None

                buf = bytearray()
                first_chunk_checked = False
                async for chunk in resp.aiter_bytes(chunk_size=16_384):
                    if time.monotonic() >= deadline:
                        return None
                    buf.extend(chunk)
                    if not first_chunk_checked and len(buf) >= 5:
                        first_chunk_checked = True
                        if not bytes(buf[:5]).startswith(b"%PDF-"):
                            return None
                    if len(buf) > max_pdf_bytes:
                        return None

                data = bytes(buf)
                return data if data.startswith(b"%PDF-") else None
        except (httpx.HTTPError, ValueError, OSError):
            return None

    return None


def _select_candidates_for_hydration(
    candidates: list[CorpusCandidate],
    max_items: int,
) -> list[int]:
    """Prioritize distinct-domain OJS/repository PDFs for maximum full-text recall."""
    eligible: list[tuple[int, int, str]] = []
    for idx, cand in enumerate(candidates):
        if cand.oa_pdf_url and cand.oa_pdf_url.startswith("https://"):
            dom = cand.domain.lower()
            url_low = cand.oa_pdf_url.lower()
            prio = 0 if any(h in dom or h in url_low for h in _PREFERRED_OA_HINTS) else 1
            eligible.append((prio, idx, dom))

    eligible.sort(key=lambda x: (x[0], x[1]))
    selected: list[int] = []
    seen_domains: set[str] = set()
    deferred: list[int] = []

    for _, idx, dom in eligible:
        if dom not in seen_domains:
            seen_domains.add(dom)
            selected.append(idx)
            if len(selected) >= max_items:
                return selected
        else:
            deferred.append(idx)

    for idx in deferred:
        selected.append(idx)
        if len(selected) >= max_items:
            break
    return selected


async def hydrate_open_access_candidates(
    candidates: list[CorpusCandidate],
    *,
    max_candidates: int = MAX_HYDRATE_CANDIDATES,
    timeout_seconds: float = 6.0,
    budget_seconds: float = MAX_HYDRATE_SECONDS,
    max_pdf_bytes: int = MAX_PDF_BYTES,
    db_session: AsyncSession | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[CorpusCandidate]:
    """Concurrently enrich open-access candidates with extracted full-text PDFs."""
    if not candidates or max_candidates <= 0:
        return list(candidates)

    target_indices = _select_candidates_for_hydration(candidates, max_candidates)
    if not target_indices:
        return list(candidates)

    result = list(candidates)
    pdf_urls = [
        result[i].oa_pdf_url
        for i in target_indices
        if result[i].oa_pdf_url and _cache_get(result[i].oa_pdf_url or "") is None
    ]
    db_hits = await _db_cache_bulk_get(
        db_session, [u for u in pdf_urls if u is not None]
    )

    sem = asyncio.Semaphore(MAX_HYDRATE_CONCURRENCY)
    deadline = time.monotonic() + max(1.0, budget_seconds)
    headers = {
        "User-Agent": (
            "VeriKaryaAcademicIntegrity/6.0 (mailto:integrity@verikarya.local)"
        ),
        "Accept": "application/pdf,application/octet-stream;q=0.8,*/*;q=0.2",
    }
    to_persist: list[tuple[str, str, str, str, str, str | None, timedelta]] = []

    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        headers=headers,
        follow_redirects=False,
        transport=transport,
    ) as client:

        async def _hydrate_one(idx: int) -> None:
            cand = result[idx]
            pdf_url = cand.oa_pdf_url
            if not pdf_url:
                return

            cached = _cache_get(pdf_url)
            if cached is None and pdf_url in db_hits:
                cached = db_hits[pdf_url][0]
            if cached is not None:
                if len(cached) > len(cand.full_text):
                    result[idx] = CorpusCandidate(
                        corpus_id=cand.corpus_id,
                        title=cand.title,
                        domain=cand.domain,
                        source_category=cand.source_category,
                        source_url=cand.source_url,
                        full_text=f"{cand.title}. {cached}"[:MAX_HYDRATE_CHARS],
                        oa_pdf_url=pdf_url,
                    )
                return

            async with sem:
                if time.monotonic() >= deadline:
                    return
                pdf_bytes = await _download_pdf_ssrf_safe(
                    client, pdf_url, deadline, max_pdf_bytes=max_pdf_bytes
                )
                if not pdf_bytes:
                    return
                extracted = await asyncio.to_thread(
                    _extract_pdf_text_sync, pdf_bytes
                )
                if len(extracted.split()) < 20:
                    return
                _cache_put(pdf_url, extracted)
                to_persist.append(
                    (
                        pdf_url,
                        pdf_url,
                        "application/pdf",
                        cand.title,
                        extracted,
                        pdf_url,
                        timedelta(days=PDF_CACHE_TTL_DAYS),
                    )
                )
                if len(extracted) > len(cand.full_text):
                    result[idx] = CorpusCandidate(
                        corpus_id=cand.corpus_id,
                        title=cand.title,
                        domain=cand.domain,
                        source_category=cand.source_category,
                        source_url=cand.source_url,
                        full_text=f"{cand.title}. {extracted}"[:MAX_HYDRATE_CHARS],
                        oa_pdf_url=pdf_url,
                    )

        await asyncio.gather(*(_hydrate_one(i) for i in target_indices))

    await _db_cache_bulk_put(db_session, to_persist)
    return result


async def _download_html_ssrf_safe(
    client: httpx.AsyncClient,
    initial_url: str,
    deadline: float,
) -> bytes | None:
    """Download public HTML/text page enforcing per-hop SSRF validation & byte cap."""
    current_url = initial_url
    for _ in range(MAX_REDIRECTS + 1):
        if time.monotonic() >= deadline:
            return None
        try:
            await validate_outbound_url_async(current_url, allowed_hosts=None)
        except ValueError:
            return None

        try:
            async with client.stream("GET", current_url) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location", "").strip()
                    if not location:
                        return None
                    current_url = urljoin(current_url, location)
                    continue

                if resp.status_code != 200:
                    return None

                ctype = resp.headers.get("content-type", "").lower()
                if ctype and not any(
                    ok in ctype for ok in ("text/html", "text/plain", "application/xhtml")
                ):
                    return None

                raw_len = resp.headers.get("content-length", "").strip()
                if raw_len.isdigit() and int(raw_len) > MAX_HTML_BYTES:
                    return None

                buf = bytearray()
                async for chunk in resp.aiter_bytes(chunk_size=16_384):
                    if time.monotonic() >= deadline:
                        return None
                    buf.extend(chunk)
                    if len(buf) > MAX_HTML_BYTES:
                        return None
                return bytes(buf) if buf else None
        except (httpx.HTTPError, ValueError, OSError):
            return None

    return None


def _select_html_candidates(
    candidates: list[CorpusCandidate],
    max_items: int,
) -> list[int]:
    """Select short-snippet HTTPS web/repository pages for Stage 1C prose hydration."""
    eligible: list[tuple[int, int, str]] = []
    for idx, cand in enumerate(candidates):
        url = (cand.source_url or "").strip()
        if (
            not url.startswith("https://")
            or cand.oa_pdf_url is not None
            or len(cand.full_text) >= 1800
        ):
            continue
        dom = cand.domain.lower()
        if dom in _SKIP_HTML_DOMAINS:
            continue
        prio = 0 if any(h in dom for h in _PREFERRED_OA_HINTS) else 1
        eligible.append((prio, idx, dom))

    eligible.sort(key=lambda x: (x[0], x[1]))
    selected: list[int] = []
    seen_domains: set[str] = set()
    deferred: list[int] = []
    for _, idx, dom in eligible:
        if dom not in seen_domains:
            seen_domains.add(dom)
            selected.append(idx)
            if len(selected) >= max_items:
                return selected
        else:
            deferred.append(idx)
    for idx in deferred:
        selected.append(idx)
        if len(selected) >= max_items:
            break
    return selected


async def hydrate_web_html_candidates(
    candidates: list[CorpusCandidate],
    *,
    max_candidates: int = MAX_HTML_CANDIDATES,
    timeout_seconds: float = 5.0,
    budget_seconds: float = MAX_HTML_SECONDS,
    max_pdf_bytes: int = MAX_PDF_BYTES,
    db_session: AsyncSession | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[CorpusCandidate]:
    """Stage 1C SSRF-safe HTML hydrator with Trafilatura, citation_pdf_url, & L2 DB cache."""
    if not candidates or max_candidates <= 0:
        return list(candidates)

    target_indices = _select_html_candidates(candidates, max_candidates)
    if not target_indices:
        return list(candidates)

    result = list(candidates)
    cache_keys = [
        f"html:{(result[i].source_url or '').strip()}"
        for i in target_indices
        if (result[i].source_url or "").strip()
        and _cache_get(f"html:{(result[i].source_url or '').strip()}") is None
    ]
    db_hits = await _db_cache_bulk_get(db_session, cache_keys)

    sem = asyncio.Semaphore(MAX_HTML_CONCURRENCY)
    deadline = time.monotonic() + max(1.0, budget_seconds)
    headers = {
        "User-Agent": (
            "VeriKaryaAcademicIntegrity/6.0 (mailto:integrity@verikarya.local)"
        ),
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8",
    }
    to_persist: list[tuple[str, str, str, str, str, str | None, timedelta]] = []

    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        headers=headers,
        follow_redirects=False,
        transport=transport,
    ) as client:

        async def _hydrate_one(idx: int) -> None:
            cand = result[idx]
            page_url = (cand.source_url or "").strip()
            if not page_url:
                return
            cache_key = f"html:{page_url}"
            cached = _cache_get(cache_key)
            discovered_pdf_cached: str | None = None
            if cached is None and cache_key in db_hits:
                cached, discovered_pdf_cached = db_hits[cache_key]
            if cached is not None:
                if len(cached) > len(cand.full_text):
                    result[idx] = CorpusCandidate(
                        corpus_id=cand.corpus_id,
                        title=cand.title,
                        domain=cand.domain,
                        source_category=cand.source_category,
                        source_url=cand.source_url,
                        full_text=f"{cand.title}. {cached}"[:MAX_HYDRATE_CHARS],
                        oa_pdf_url=discovered_pdf_cached or cand.oa_pdf_url,
                    )
                return

            async with sem:
                if time.monotonic() >= deadline:
                    return
                raw_html = await _download_html_ssrf_safe(
                    client, page_url, deadline
                )
                if not raw_html:
                    return
                html_prose, discovered_pdf = await asyncio.to_thread(
                    _extract_html_and_meta_sync, raw_html, page_url
                )

                best_text = html_prose
                best_ctype = "text/html"
                ttl = timedelta(hours=HTML_CACHE_TTL_HOURS)

                if discovered_pdf and time.monotonic() < deadline:
                    pdf_bytes = await _download_pdf_ssrf_safe(
                        client,
                        discovered_pdf,
                        deadline,
                        max_pdf_bytes=max_pdf_bytes,
                    )
                    if pdf_bytes:
                        pdf_text = await asyncio.to_thread(
                            _extract_pdf_text_sync, pdf_bytes
                        )
                        if len(pdf_text.split()) >= 15 and len(pdf_text) > len(best_text):
                            best_text = pdf_text
                            best_ctype = "application/pdf"
                            ttl = timedelta(days=PDF_CACHE_TTL_DAYS)

                if len(best_text.split()) < 15:
                    return
                _cache_put(cache_key, best_text)
                to_persist.append(
                    (
                        cache_key,
                        page_url,
                        best_ctype,
                        cand.title,
                        best_text,
                        discovered_pdf,
                        ttl,
                    )
                )
                if len(best_text) > len(cand.full_text):
                    result[idx] = CorpusCandidate(
                        corpus_id=cand.corpus_id,
                        title=cand.title,
                        domain=cand.domain,
                        source_category=cand.source_category,
                        source_url=cand.source_url,
                        full_text=f"{cand.title}. {best_text}"[:MAX_HYDRATE_CHARS],
                        oa_pdf_url=discovered_pdf or cand.oa_pdf_url,
                    )

        await asyncio.gather(*(_hydrate_one(i) for i in target_indices))

    await _db_cache_bulk_put(db_session, to_persist)
    return result
