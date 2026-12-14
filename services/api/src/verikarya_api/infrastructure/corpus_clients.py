"""Multi-Corpus Live Retriever v5.0 with CORE, Semantic Scholar, arXiv & pluggable web search."""

from __future__ import annotations

import asyncio
import hashlib
import re
import threading
import time
from collections import OrderedDict
from typing import TYPE_CHECKING
from urllib.parse import quote, urlencode

import httpx
from similarity_core.models import CorpusCandidate
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from ..services.provider_config_service import ResolvedTenantProviderKeys

from ..core.config import settings
from ..core.security import validate_outbound_url_async
from .corpus_parsers import (
    dedupe_corpus_candidates,
    parse_arxiv_atom,
    parse_core_results,
    parse_crossref_items,
    parse_crossref_single_work,
    parse_datacite_items,
    parse_datacite_single_work,
    parse_doaj_results,
    parse_europepmc_results,
    parse_openaire_results,
    parse_openalex_works,
    parse_semantic_scholar_results,
    parse_web_search_items,
    parse_wikipedia_pages,
)
from .oa_hydrator import (
    hydrate_open_access_candidates,
    hydrate_web_html_candidates,
)

TRICORPUS_ALLOWED_HOSTS = frozenset(
    {
        "api.openalex.org",
        "api.crossref.org",
        "api.datacite.org",
        "doaj.org",
        "api.openaire.eu",
        "www.ebi.ac.uk",
        "api.core.ac.uk",
        "api.semanticscholar.org",
        "export.arxiv.org",
        "id.wikipedia.org",
        "en.wikipedia.org",
        "api.search.brave.com",
        "api.exa.ai",
        "api.tavily.com",
        "google.serper.dev",
    }
)
OPENALEX_ALLOWED_HOSTS = frozenset({"api.openalex.org"})

MAX_CONCURRENT_REQUESTS = 16
MAX_OPENALEX_QUERIES = 16
MAX_OPENALEX_FULLTEXT_QUERIES = 14
MAX_CROSSREF_QUERIES = 10
MAX_DATACITE_QUERIES = 12
MAX_DOAJ_QUERIES = 14
MAX_OPENAIRE_QUERIES = 14
MAX_EUROPEPMC_QUERIES = 10
MAX_CORE_QUERIES = 12
MAX_S2_QUERIES = 8
MAX_ARXIV_QUERIES = 6
MAX_WIKIPEDIA_QUERIES = 12
MAX_CITED_DOI_LOOKUPS = 12
MAX_WEB_QUERIES = 36
MAX_RETRIEVAL_SECONDS = 95.0
QUERY_CACHE_TTL_SECONDS = 86_400.0
MAX_QUERY_CACHE_ENTRIES = 1024

_QUERY_CACHE: OrderedDict[str, tuple[float, list[CorpusCandidate]]] = OrderedDict()
_QUERY_CACHE_LOCK = threading.Lock()


def clear_query_cache() -> None:
    """Clear L1 24h query result cache (used by tests & maintenance)."""
    with _QUERY_CACHE_LOCK:
        _QUERY_CACHE.clear()


def _qcache_key(provider: str, query: str) -> str:
    norm = " ".join(query.lower().split())
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]
    return f"vk:qcache:{provider}:{digest}"


def _qcache_get(provider: str, query: str) -> list[CorpusCandidate] | None:
    key = _qcache_key(provider, query)
    now = time.monotonic()
    with _QUERY_CACHE_LOCK:
        hit = _QUERY_CACHE.get(key)
        if hit is None:
            return None
        expires_at, items = hit
        if expires_at <= now:
            _QUERY_CACHE.pop(key, None)
            return None
        _QUERY_CACHE.move_to_end(key)
        return list(items)


def _qcache_put(provider: str, query: str, items: list[CorpusCandidate]) -> None:
    key = _qcache_key(provider, query)
    expires_at = time.monotonic() + QUERY_CACHE_TTL_SECONDS
    with _QUERY_CACHE_LOCK:
        _QUERY_CACHE[key] = (expires_at, list(items))
        _QUERY_CACHE.move_to_end(key)
        while len(_QUERY_CACHE) > MAX_QUERY_CACHE_ENTRIES:
            _QUERY_CACHE.popitem(last=False)

_DATACITE_DOI_PREFIXES = ("10.5281/", "10.17605/", "10.48550/", "10.6084/", "10.5061/")
_SAFE_DOI_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")
_COMPACT_STOPWORDS = frozenset(
    {
        "dan", "yang", "di", "ke", "dari", "pada", "untuk", "dengan", "dalam",
        "adalah", "itu", "ini", "atau", "sebagai", "oleh", "tersebut", "dapat",
        "akan", "telah", "juga", "tidak", "lebih", "secara", "bahwa", "agar",
        "serta", "antara", "sehingga", "merupakan", "yaitu", "yakni", "hal",
        "sebuah", "suatu", "melalui", "terhadap", "karena", "namun", "tetapi",
        "the", "and", "of", "to", "in", "a", "is", "for", "that", "on", "with",
        "as", "by", "are", "this", "from", "be", "an", "or", "at", "which",
        "was", "were", "it", "its", "into", "their", "these", "those", "using",
        "based", "study", "analysis", "research", "approach", "method",
    }
)


def _dedupe_queries(queries: list[str], limit: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for q in queries:
        cleaned = " ".join(q.split()).strip()[:160]
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            out.append(cleaned)
        if len(out) >= limit:
            break
    return out


def _compact_keywords(query: str, max_words: int = 4) -> str:
    """Reduce a long phrase to 3-4 distinctive keywords for strict-AND scholarly APIs."""
    raw_tokens = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", query)
    deduped: list[tuple[int, str]] = []
    seen: set[str] = set()
    for idx, tok in enumerate(raw_tokens):
        low = tok.lower()
        if low in _COMPACT_STOPWORDS or low in seen or low.isdigit():
            continue
        seen.add(low)
        deduped.append((idx, low))
    if not deduped:
        return " ".join(query.split()[:max_words]).strip()
    ranked = sorted(deduped, key=lambda x: (-len(x[1]), x[0]))[:max_words]
    ordered = [word for _, word in sorted(ranked, key=lambda x: x[0])]
    return " ".join(ordered)


def _dedupe_compact_queries(
    queries: list[str], limit: int, max_words: int = 4
) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for q in queries:
        compact = _compact_keywords(q, max_words=max_words)
        words = compact.split()
        if len(words) < 2:
            continue
        key = " ".join(sorted(words))
        if key not in seen:
            seen.add(key)
            out.append(compact)
        if len(out) >= limit:
            break
    return out


def _polite_email(
    provider_keys: ResolvedTenantProviderKeys | None = None,
) -> str:
    raw = (
        provider_keys.polite_email
        if provider_keys is not None and provider_keys.polite_email.strip()
        else settings.polite_email
    )
    email = raw.strip()
    return email if "@" in email else "integrity@verikarya.org"


def _retry_after_seconds(resp: httpx.Response) -> float:
    raw = resp.headers.get("retry-after", "").strip()
    try:
        return float(raw) if raw else 0.0
    except ValueError:
        return 0.0


async def _guarded_get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    await validate_outbound_url_async(url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS)
    return await client.get(url)


async def _fetch_openalex_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    oa_tripped: asyncio.Event,
    query: str,
    deadline: float,
    stats: dict[str, int],
    *,
    openalex_api_key: str = "",
) -> list[CorpusCandidate]:
    if oa_tripped.is_set() or time.monotonic() >= deadline:
        return []
    q_params: dict[str, str] = {
        "search": query,
        "per-page": "6",
        "include_xpac": "true",
    }
    if openalex_api_key.strip():
        q_params["api_key"] = openalex_api_key.strip()
    url = f"https://api.openalex.org/works?{urlencode(q_params)}"
    async with global_sem, host_sem:
        if oa_tripped.is_set() or time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                stats["oa_429"] += 1
                oa_tripped.set()
                return []
            if resp.status_code != 200:
                return []
            return parse_openalex_works(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["oa_err"] += 1
            return []


async def _fetch_openalex_fulltext_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    oa_tripped: asyncio.Event,
    query: str,
    deadline: float,
    stats: dict[str, int],
    *,
    openalex_api_key: str = "",
) -> list[CorpusCandidate]:
    """Query OpenAlex fulltext.search index to catch body/table matches & OJS PDFs."""
    if oa_tripped.is_set() or time.monotonic() >= deadline:
        return []
    safe_q = query.replace(",", " ").replace(":", " ").strip()[:110]
    if not safe_q:
        return []
    q_params: dict[str, str] = {
        "filter": f"fulltext.search:{safe_q}",
        "per-page": "5",
        "include_xpac": "true",
    }
    if openalex_api_key.strip():
        q_params["api_key"] = openalex_api_key.strip()
    url = f"https://api.openalex.org/works?{urlencode(q_params)}"
    async with global_sem, host_sem:
        if oa_tripped.is_set() or time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                stats["oa_429"] += 1
                oa_tripped.set()
                return []
            if resp.status_code != 200:
                return []
            return parse_openalex_works(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["oa_err"] += 1
            return []


async def _fetch_datacite_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    """Query DataCite REST API /dois for Zenodo, OSF, and repository papers."""
    if time.monotonic() >= deadline:
        return []
    params = urlencode({"query": query[:120], "page[size]": "6"})
    url = f"https://api.datacite.org/dois?{params}"
    async with global_sem, host_sem:
        if time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                stats["dc_429"] += 1
                return []
            if resp.status_code != 200:
                return []
            return parse_datacite_items(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["dc_err"] += 1
            return []


async def _fetch_crossref_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    cr_tripped: asyncio.Event,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    if cr_tripped.is_set() or time.monotonic() >= deadline:
        return []
    params = urlencode(
        {
            "query.bibliographic": query,
            "rows": "6",
            "mailto": _polite_email(),
            "select": "DOI,title,abstract,URL,resource,link,container-title,type",
        }
    )
    url = f"https://api.crossref.org/works?{params}"
    async with global_sem, host_sem:
        if cr_tripped.is_set() or time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                ra = _retry_after_seconds(resp)
                if ra <= 2.0 and time.monotonic() + 0.7 < deadline:
                    await asyncio.sleep(max(0.45, ra))
                    resp = await _guarded_get(client, url)
                if resp.status_code == 429:
                    stats["cr_429"] += 1
                    if ra > 10.0 or stats["cr_429"] >= 2:
                        cr_tripped.set()
                    return []
            if resp.status_code != 200:
                return []
            return parse_crossref_items(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["cr_err"] += 1
            return []


async def _fetch_cited_doi_candidate(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    cr_sem: asyncio.Semaphore,
    dc_sem: asyncio.Semaphore,
    cr_tripped: asyncio.Event,
    doi: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    """Fetch exact paper cited in the manuscript bibliography for direct comparison."""
    clean_doi = doi.strip()
    if (
        not _SAFE_DOI_RE.match(clean_doi)
        or ".." in clean_doi
        or time.monotonic() >= deadline
    ):
        return []
    encoded = quote(clean_doi, safe="")
    prefer_datacite = clean_doi.startswith(_DATACITE_DOI_PREFIXES)

    if prefer_datacite or cr_tripped.is_set():
        url = f"https://api.datacite.org/dois/{encoded}"
        async with global_sem, dc_sem:
            if time.monotonic() >= deadline:
                return []
            try:
                resp = await _guarded_get(client, url)
                if resp.status_code == 200:
                    return parse_datacite_single_work(resp.json())
            except (httpx.HTTPError, ValueError, TypeError):
                stats["dc_err"] += 1
        return []

    url = (
        f"https://api.crossref.org/works/{encoded}?"
        f"{urlencode({'mailto': _polite_email()})}"
    )
    async with global_sem, cr_sem:
        if cr_tripped.is_set() or time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 200:
                return parse_crossref_single_work(resp.json())
            if resp.status_code == 429:
                stats["cr_429"] += 1
                if stats["cr_429"] >= 2:
                    cr_tripped.set()
        except (httpx.HTTPError, ValueError, TypeError):
            stats["cr_err"] += 1
    return []


async def _fetch_doaj_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    if time.monotonic() >= deadline:
        return []
    encoded_q = quote(query[:100], safe="")
    url = f"https://doaj.org/api/search/articles/{encoded_q}?pageSize=6"
    async with global_sem, host_sem:
        if time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                stats["doaj_429"] += 1
                return []
            if resp.status_code != 200:
                return []
            return parse_doaj_results(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["doaj_err"] += 1
            return []


async def _fetch_openaire_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    if time.monotonic() >= deadline:
        return []
    params = urlencode({"format": "json", "size": "6", "keywords": query[:100]})
    url = f"https://api.openaire.eu/search/publications?{params}"
    async with global_sem, host_sem:
        if time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                stats["oaire_429"] += 1
                return []
            if resp.status_code != 200:
                return []
            return parse_openaire_results(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["oaire_err"] += 1
            return []


async def _fetch_europepmc_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    """Query Europe PMC core REST API (keyless, full abstracts + OA PDF URLs)."""
    if time.monotonic() >= deadline:
        return []
    params = urlencode(
        {
            "query": query[:100],
            "resultType": "core",
            "format": "json",
            "pageSize": "6",
        }
    )
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{params}"
    async with global_sem, host_sem:
        if time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code == 429:
                stats["epmc_429"] += 1
                return []
            if resp.status_code != 200:
                return []
            return parse_europepmc_results(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["epmc_err"] += 1
            return []


async def _fetch_wikipedia_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    lang: str,
    topic: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    if time.monotonic() >= deadline:
        return []
    host = f"{lang}.wikipedia.org"
    search_params = urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": topic,
            "srlimit": "3",
            "format": "json",
        }
    )
    search_url = f"https://{host}/w/api.php?{search_params}"
    async with global_sem, host_sem:
        if time.monotonic() >= deadline:
            return []
        try:
            s_resp = await _guarded_get(client, search_url)
            if s_resp.status_code != 200:
                return []
            s_body = s_resp.json()
            q_obj = s_body.get("query", {}) if isinstance(s_body, dict) else {}
            hits = q_obj.get("search", []) if isinstance(q_obj, dict) else []
            pageids = [
                str(h["pageid"])
                for h in hits
                if isinstance(h, dict) and h.get("pageid")
            ]
            if not pageids:
                return []

            ext_params = urlencode(
                {
                    "action": "query",
                    "prop": "extracts",
                    "exchars": "10000",
                    "explaintext": "1",
                    "pageids": "|".join(pageids),
                    "format": "json",
                }
            )
            e_resp = await _guarded_get(
                client, f"https://{host}/w/api.php?{ext_params}"
            )
            if e_resp.status_code != 200:
                return []
            return parse_wikipedia_pages(e_resp.json(), lang=lang, host=host)
        except (httpx.HTTPError, ValueError, TypeError):
            stats["wiki_err"] += 1
            return []


async def _fetch_core_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    core_tripped: asyncio.Event,
    query: str,
    deadline: float,
    stats: dict[str, int],
    *,
    core_api_key: str = "",
) -> list[CorpusCandidate]:
    """Query CORE API v3 for institutional repository full texts & OA PDFs."""
    if core_tripped.is_set() or time.monotonic() >= deadline:
        return []
    params = urlencode({"q": query[:110], "limit": "5"})
    url = f"https://api.core.ac.uk/v3/search/works?{params}"
    req_headers: dict[str, str] = {}
    if core_api_key.strip():
        req_headers["Authorization"] = f"Bearer {core_api_key.strip()}"
    async with global_sem, host_sem:
        if core_tripped.is_set() or time.monotonic() >= deadline:
            return []
        try:
            await validate_outbound_url_async(
                url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS
            )
            resp = await client.get(url, headers=req_headers)
            if resp.status_code in (401, 403, 429):
                stats["core_429"] += 1
                core_tripped.set()
                return []
            if resp.status_code != 200:
                return []
            return parse_core_results(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["core_err"] += 1
            return []


async def _fetch_semantic_scholar_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    s2_tripped: asyncio.Event,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    """Query Semantic Scholar Graph API (200M+ papers with abstracts & OA PDFs)."""
    if s2_tripped.is_set() or time.monotonic() >= deadline:
        return []
    params = urlencode(
        {
            "query": query[:100],
            "limit": "5",
            "fields": "paperId,title,abstract,url,openAccessPdf,externalIds,publicationTypes",
        }
    )
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?{params}"
    req_headers: dict[str, str] = {}
    if settings.semantic_scholar_api_key.strip():
        req_headers["x-api-key"] = settings.semantic_scholar_api_key.strip()
    async with global_sem, host_sem:
        if s2_tripped.is_set() or time.monotonic() >= deadline:
            return []
        try:
            await validate_outbound_url_async(
                url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS
            )
            resp = await client.get(url, headers=req_headers)
            if resp.status_code in (403, 429):
                stats["s2_429"] += 1
                s2_tripped.set()
                return []
            if resp.status_code != 200:
                return []
            return parse_semantic_scholar_results(resp.json())
        except (httpx.HTTPError, ValueError, TypeError):
            stats["s2_err"] += 1
            return []


async def _fetch_arxiv_batch(
    client: httpx.AsyncClient,
    global_sem: asyncio.Semaphore,
    host_sem: asyncio.Semaphore,
    query: str,
    deadline: float,
    stats: dict[str, int],
) -> list[CorpusCandidate]:
    """Query arXiv Atom API for open-access preprints."""
    if time.monotonic() >= deadline:
        return []
    params = urlencode(
        {"search_query": f"all:{query[:90]}", "start": "0", "max_results": "4"}
    )
    url = f"https://export.arxiv.org/api/query?{params}"
    async with global_sem, host_sem:
        if time.monotonic() >= deadline:
            return []
        try:
            resp = await _guarded_get(client, url)
            if resp.status_code != 200:
                return []
            return parse_arxiv_atom(resp.text)
        except (httpx.HTTPError, ValueError, TypeError):
            stats["arxiv_err"] += 1
            return []


async def _fetch_optional_web_batch(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    query: str,
    deadline: float,
    *,
    brave_key: str = "",
    exa_key: str = "",
    serper_key: str = "",
    tavily_key: str = "",
) -> list[CorpusCandidate]:
    if time.monotonic() >= deadline:
        return []
    found: list[CorpusCandidate] = []

    if brave_key.strip() and time.monotonic() < deadline:
        cached = _qcache_get("brave", query)
        if cached is not None:
            found.extend(cached)
        else:
            url = (
                "https://api.search.brave.com/res/v1/web/search?"
                + urlencode({"q": query, "count": "6"})
            )
            async with sem:
                try:
                    await validate_outbound_url_async(
                        url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS
                    )
                    resp = await client.get(
                        url,
                        headers={"X-Subscription-Token": brave_key.strip()},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        web_obj = (
                            data.get("web", {}) if isinstance(data, dict) else {}
                        )
                        rows = (
                            web_obj.get("results", [])
                            if isinstance(web_obj, dict)
                            else []
                        )
                        parsed = parse_web_search_items(
                            rows,
                            provider_prefix="brave",
                            url_key="url",
                            title_key="title",
                            snippet_key="description",
                        )
                        _qcache_put("brave", query, parsed)
                        found.extend(parsed)
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

    if exa_key.strip() and time.monotonic() < deadline:
        cached = _qcache_get("exa", query)
        if cached is not None:
            found.extend(cached)
        else:
            url = "https://api.exa.ai/search"
            async with sem:
                try:
                    await validate_outbound_url_async(
                        url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS
                    )
                    resp = await client.post(
                        url,
                        headers={
                            "x-api-key": exa_key.strip(),
                            "Content-Type": "application/json",
                        },
                        json={
                            "query": query,
                            "numResults": 5,
                            "type": "auto",
                            "contents": {"text": {"maxCharacters": 4000}},
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        rows = (
                            data.get("results", [])
                            if isinstance(data, dict)
                            else []
                        )
                        parsed = parse_web_search_items(
                            rows,
                            provider_prefix="exa",
                            url_key="url",
                            title_key="title",
                            snippet_key="text",
                        )
                        _qcache_put("exa", query, parsed)
                        found.extend(parsed)
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

    if serper_key.strip() and time.monotonic() < deadline:
        cached = _qcache_get("serper", query)
        if cached is not None:
            found.extend(cached)
        else:
            url = "https://google.serper.dev/search"
            async with sem:
                try:
                    await validate_outbound_url_async(
                        url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS
                    )
                    resp = await client.post(
                        url,
                        headers={"X-API-KEY": serper_key.strip()},
                        json={"q": query, "num": 6},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        rows = (
                            data.get("organic", [])
                            if isinstance(data, dict)
                            else []
                        )
                        parsed = parse_web_search_items(
                            rows,
                            provider_prefix="serper",
                            url_key="link",
                            title_key="title",
                            snippet_key="snippet",
                        )
                        _qcache_put("serper", query, parsed)
                        found.extend(parsed)
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

    if settings.searxng_base_url.strip() and time.monotonic() < deadline:
        cached = _qcache_get("searxng", query)
        if cached is not None:
            found.extend(cached)
        else:
            base = settings.searxng_base_url.strip().rstrip("/")
            url = f"{base}/search?{urlencode({'q': query, 'format': 'json'})}"
            async with sem:
                try:
                    await validate_outbound_url_async(url, allowed_hosts=None)
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        data = resp.json()
                        rows = (
                            data.get("results", [])
                            if isinstance(data, dict)
                            else []
                        )
                        parsed = parse_web_search_items(
                            rows[:6],
                            provider_prefix="searxng",
                            url_key="url",
                            title_key="title",
                            snippet_key="content",
                        )
                        _qcache_put("searxng", query, parsed)
                        found.extend(parsed)
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

    if tavily_key.strip() and time.monotonic() < deadline:
        cached = _qcache_get("tavily", query)
        if cached is not None:
            found.extend(cached)
        else:
            url = "https://api.tavily.com/search"
            async with sem:
                try:
                    await validate_outbound_url_async(
                        url, allowed_hosts=TRICORPUS_ALLOWED_HOSTS
                    )
                    resp = await client.post(
                        url,
                        json={
                            "api_key": tavily_key.strip(),
                            "query": query,
                            "max_results": 5,
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        rows = (
                            data.get("results", [])
                            if isinstance(data, dict)
                            else []
                        )
                        parsed = parse_web_search_items(
                            rows,
                            provider_prefix="tavily",
                            url_key="url",
                            title_key="title",
                            snippet_key="content",
                        )
                        _qcache_put("tavily", query, parsed)
                        found.extend(parsed)
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

    return found


def _has_optional_web_provider(
    *,
    brave_key: str = "",
    exa_key: str = "",
    serper_key: str = "",
    tavily_key: str = "",
) -> bool:
    return bool(
        brave_key.strip()
        or exa_key.strip()
        or serper_key.strip()
        or settings.searxng_base_url.strip()
        or tavily_key.strip()
    )


def _build_web_queries(
    oa_queries: list[str], explicit_web_queries: list[str] | None = None
) -> list[str]:
    """Mix exact-phrase web queries with Indonesian campus repository queries."""
    cap = max(12, min(45, settings.max_web_queries))
    if explicit_web_queries:
        return _dedupe_queries(explicit_web_queries, cap)
    base = oa_queries[:cap]
    out: list[str] = []
    for idx, q in enumerate(base):
        out.append(q)
        if idx < max(4, cap // 4):
            compact = _compact_keywords(q, max_words=5)
            if len(compact.split()) >= 3:
                out.append(f"site:.ac.id {compact}")
    return _dedupe_queries(out, cap)


async def fetch_live_tricorpus_candidates(
    scholarly_queries: list[str],
    wikipedia_queries: list[str] | None = None,
    *,
    web_queries: list[str] | None = None,
    cited_dois: list[str] | None = None,
    enable_live: bool = True,
    enable_oa_hydration: bool | None = None,
    timeout_seconds: float = 6.5,
    db_session: AsyncSession | None = None,
    provider_keys: ResolvedTenantProviderKeys | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[list[CorpusCandidate], list[str]]:
    """Query OpenAlex, Crossref, DataCite, DOAJ, OpenAIRE, CORE, EuropePMC, Wiki, Web & OA PDFs."""
    if not enable_live:
        return ([], [])

    oa_key = (
        provider_keys.openalex_api_key
        if provider_keys is not None
        else settings.openalex_api_key
    )
    core_key = (
        provider_keys.core_api_key
        if provider_keys is not None
        else settings.core_api_key
    )
    brave_key = (
        provider_keys.brave_search_api_key
        if provider_keys is not None
        else settings.brave_search_api_key
    )
    exa_key = (
        provider_keys.exa_api_key
        if provider_keys is not None
        else settings.exa_api_key
    )
    serper_key = (
        provider_keys.serper_api_key
        if provider_keys is not None
        else settings.serper_api_key
    )
    tavily_key = (
        provider_keys.tavily_api_key
        if provider_keys is not None
        else settings.tavily_api_key
    )

    hydrate_flag = (
        settings.enable_oa_pdf_hydration
        if enable_oa_hydration is None
        else enable_oa_hydration
    )
    oa_queries = _dedupe_queries(scholarly_queries, MAX_OPENALEX_QUERIES)
    oa_ft_queries = oa_queries[:MAX_OPENALEX_FULLTEXT_QUERIES]
    cr_queries = oa_queries[:MAX_CROSSREF_QUERIES]
    doaj_queries = _dedupe_compact_queries(scholarly_queries, MAX_DOAJ_QUERIES, 3)
    oaire_queries = _dedupe_compact_queries(scholarly_queries, MAX_OPENAIRE_QUERIES, 3)
    dc_queries = _dedupe_compact_queries(scholarly_queries, MAX_DATACITE_QUERIES, 4)
    epmc_queries = _dedupe_compact_queries(scholarly_queries, MAX_EUROPEPMC_QUERIES, 4)
    core_queries = _dedupe_compact_queries(scholarly_queries, MAX_CORE_QUERIES, 4)
    s2_queries = (
        _dedupe_compact_queries(scholarly_queries, MAX_S2_QUERIES, 4)
        if settings.allow_noncommercial_s2
        else []
    )
    arxiv_queries = _dedupe_compact_queries(scholarly_queries, MAX_ARXIV_QUERIES, 4)
    wiki_queries = _dedupe_queries(
        wikipedia_queries or [], MAX_WIKIPEDIA_QUERIES
    )
    unique_dois = _dedupe_queries(cited_dois or [], MAX_CITED_DOI_LOOKUPS)
    resolved_web_queries = _build_web_queries(oa_queries, web_queries)
    if not oa_queries and not wiki_queries and not unique_dois and not resolved_web_queries:
        return ([], [])

    headers = {
        "User-Agent": (
            f"VeriKaryaAcademicIntegrity/6.0 (mailto:{_polite_email(provider_keys)})"
        )
    }
    global_sem = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    oa_sem = asyncio.Semaphore(6)
    cr_sem = asyncio.Semaphore(4)
    dc_sem = asyncio.Semaphore(4)
    doaj_sem = asyncio.Semaphore(4)
    oaire_sem = asyncio.Semaphore(4)
    epmc_sem = asyncio.Semaphore(4)
    core_sem = asyncio.Semaphore(4)
    s2_sem = asyncio.Semaphore(2)
    arxiv_sem = asyncio.Semaphore(2)
    wiki_sem = asyncio.Semaphore(4)
    oa_tripped = asyncio.Event()
    cr_tripped = asyncio.Event()
    core_tripped = asyncio.Event()
    s2_tripped = asyncio.Event()
    budget_s = max(20.0, float(settings.retrieval_budget_seconds or MAX_RETRIEVAL_SECONDS))
    meta_deadline = time.monotonic() + max(14.0, budget_s - 40.0)
    stats = {
        "oa_429": 0,
        "oa_err": 0,
        "cr_429": 0,
        "cr_err": 0,
        "dc_429": 0,
        "dc_err": 0,
        "doaj_429": 0,
        "doaj_err": 0,
        "oaire_429": 0,
        "oaire_err": 0,
        "epmc_429": 0,
        "epmc_err": 0,
        "core_429": 0,
        "core_err": 0,
        "s2_429": 0,
        "s2_err": 0,
        "arxiv_err": 0,
        "wiki_err": 0,
    }

    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        headers=headers,
        follow_redirects=False,
        transport=transport,
    ) as client:
        # Round-robin interleave across all 7 scholarly/web APIs + cited DOIs
        doi_list = [
            _fetch_cited_doi_candidate(
                client,
                global_sem,
                cr_sem,
                dc_sem,
                cr_tripped,
                d,
                meta_deadline,
                stats,
            )
            for d in unique_dois
        ]
        doaj_list = [
            _fetch_doaj_batch(
                client, global_sem, doaj_sem, q, meta_deadline, stats
            )
            for q in doaj_queries
        ]
        oaire_list = [
            _fetch_openaire_batch(
                client, global_sem, oaire_sem, q, meta_deadline, stats
            )
            for q in oaire_queries
        ]
        dc_list = [
            _fetch_datacite_batch(
                client, global_sem, dc_sem, q, meta_deadline, stats
            )
            for q in dc_queries
        ]
        epmc_list = [
            _fetch_europepmc_batch(
                client, global_sem, epmc_sem, q, meta_deadline, stats
            )
            for q in epmc_queries
        ]
        cr_list = [
            _fetch_crossref_batch(
                client, global_sem, cr_sem, cr_tripped, q, meta_deadline, stats
            )
            for q in cr_queries
        ]
        oa_ft_list = [
            _fetch_openalex_fulltext_batch(
                client,
                global_sem,
                oa_sem,
                oa_tripped,
                q,
                meta_deadline,
                stats,
                openalex_api_key=oa_key,
            )
            for q in oa_ft_queries
        ]
        oa_list = [
            _fetch_openalex_batch(
                client,
                global_sem,
                oa_sem,
                oa_tripped,
                q,
                meta_deadline,
                stats,
                openalex_api_key=oa_key,
            )
            for q in oa_queries
        ]
        core_list = [
            _fetch_core_batch(
                client,
                global_sem,
                core_sem,
                core_tripped,
                q,
                meta_deadline,
                stats,
                core_api_key=core_key,
            )
            for q in core_queries
        ]
        s2_list = [
            _fetch_semantic_scholar_batch(
                client, global_sem, s2_sem, s2_tripped, q, meta_deadline, stats
            )
            for q in s2_queries
        ]
        arxiv_list = [
            _fetch_arxiv_batch(
                client, global_sem, arxiv_sem, q, meta_deadline, stats
            )
            for q in arxiv_queries
        ]
        wiki_list = [
            _fetch_wikipedia_batch(
                client, global_sem, wiki_sem, lang, wq, meta_deadline, stats
            )
            for wq in wiki_queries
            for lang in ("id", "en")
        ]
        queues = [
            doi_list,
            doaj_list,
            oaire_list,
            core_list,
            s2_list,
            dc_list,
            epmc_list,
            arxiv_list,
            cr_list,
            wiki_list,
            oa_ft_list,
            oa_list,
        ]
        coros = []
        max_len = max((len(q) for q in queues), default=0)
        for idx in range(max_len):
            for queue in queues:
                if idx < len(queue):
                    coros.append(queue[idx])
        if _has_optional_web_provider(
            brave_key=brave_key,
            exa_key=exa_key,
            serper_key=serper_key,
            tavily_key=tavily_key,
        ):
            coros.extend(
                _fetch_optional_web_batch(
                    client,
                    global_sem,
                    q,
                    meta_deadline,
                    brave_key=brave_key,
                    exa_key=exa_key,
                    serper_key=serper_key,
                    tavily_key=tavily_key,
                )
                for q in resolved_web_queries
            )
        batches = await asyncio.gather(*coros)

    raw_candidates = [cand for batch in batches for cand in batch]
    candidates = dedupe_corpus_candidates(raw_candidates)

    if hydrate_flag and candidates:
        candidates = await hydrate_open_access_candidates(
            candidates,
            timeout_seconds=min(timeout_seconds, 6.0),
            db_session=db_session,
            transport=transport,
        )
        if settings.enable_web_html_hydration:
            candidates = await hydrate_web_html_candidates(
                candidates,
                timeout_seconds=min(timeout_seconds, 5.0),
                db_session=db_session,
                transport=transport,
            )

    warnings: list[str] = []
    if stats["oa_429"] > 0:
        if oa_key.strip():
            warnings.append(
                "OpenAlex API mencapai batas laju (HTTP 429); dialihkan ke "
                "DOAJ, OpenAIRE, DataCite, Europe PMC, Crossref & Wikipedia."
            )
        else:
            warnings.append(
                "OpenAlex API mencapai kuota harian IP tanpa API key (HTTP 429); "
                "pemindaian aktif menggunakan DOAJ, OpenAIRE, DataCite, Europe PMC, "
                "Crossref & Wikipedia (opsional: set VERIKARYA_OPENALEX_API_KEY)."
            )
    if stats["cr_429"] > 0:
        warnings.append(
            "Crossref API mencapai batas laju (HTTP 429); sebagian metadata "
            "dialihkan ke DataCite/DOAJ/OpenAIRE."
        )
    if stats["dc_429"] > 0:
        warnings.append(
            "DataCite API mencapai batas laju (HTTP 429); sebagian repositori dilewati."
        )
    if stats["doaj_429"] > 0:
        warnings.append(
            "DOAJ API mencapai batas laju (HTTP 429); sebagian jurnal SINTA/OJS dilewati."
        )
    if stats["oaire_429"] > 0:
        warnings.append(
            "OpenAIRE API mencapai batas laju (HTTP 429); sebagian repositori dilewati."
        )
    if stats["epmc_429"] > 0:
        warnings.append(
            "Europe PMC API mencapai batas laju (HTTP 429); sebagian jurnal dilewati."
        )
    if not candidates and (
        stats["oa_err"]
        + stats["cr_err"]
        + stats["dc_err"]
        + stats["doaj_err"]
        + stats["oaire_err"]
        + stats["epmc_err"]
        > 0
    ):
        warnings.append(
            "Koneksi korpus daring tidak tersedia saat ini; menggunakan indeks lokal."
        )
    return (candidates, warnings)


async def fetch_openalex_candidates(
    queries: list[str],
    enable_live: bool = True,
    timeout_seconds: float = 5.0,
) -> tuple[list[CorpusCandidate], list[str]]:
    """Backward-compatible wrapper delegating to Multi-Corpus Live Retriever v4.1."""
    return await fetch_live_tricorpus_candidates(
        queries,
        wikipedia_queries=[],
        enable_live=enable_live,
        timeout_seconds=timeout_seconds,
    )
