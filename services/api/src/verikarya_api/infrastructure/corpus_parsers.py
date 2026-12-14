"""Pure response parsers & classifier for Multi-Corpus Live Retriever v5.0."""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urlparse

from similarity_core.models import CorpusCandidate, SourceCategory

MAX_ABSTRACT_INDEX = 5_000
_JATS_TAG_RE = re.compile(r"<[^>]+>")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_INTERNET_DOMAIN_HINTS = (
    "arxiv.org",
    "zenodo.org",
    "osf.io",
    "researchgate.net",
    "academia.edu",
    "scribd.com",
    "wikipedia.org",
    "repository.",
    "repo.",
    "eprints.",
    "digilib.",
    "dspace.",
    "etd.",
    "lib.",
    "library.",
    "kc.",
    "neliti.com",
    "123dok.",
    "docplayer.",
    "slideshare.net",
    "blogspot.",
    "wordpress.",
    "hdl.handle.net",
    "moam.info",
    "adoc.pub",
    "doku.pub",
    "docobook.com",
    "widuri.",
    "github.com",
    "medium.com",
    "docs.oracle.com",
    "coursehero.com",
    "studocu.com",
    "karyailmiah.",
    "simki.",
    "scholar.unand.ac.id",
)
_INTERNET_WORK_TYPES = frozenset(
    {"preprint", "posted-content", "dataset", "dissertation", "report", "thesis"}
)


def reconstruct_abstract(inverted_index: object) -> str:
    """Safely reconstruct OpenAlex inverted-index abstract with position cap."""
    if not isinstance(inverted_index, dict):
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inverted_index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int) and 0 <= pos < MAX_ABSTRACT_INDEX:
                pos_map[pos] = word
    if not pos_map:
        return ""
    return " ".join(w for _, w in sorted(pos_map.items())).strip()


def clean_jats_xml(raw_abstract: object) -> str:
    """Strip HTML/JATS XML tags and normalize whitespace safely."""
    if not isinstance(raw_abstract, str) or not raw_abstract.strip():
        return ""
    stripped = _JATS_TAG_RE.sub(" ", raw_abstract)
    return " ".join(html.unescape(stripped).split()).strip()


def safe_hostname(url: str | None, fallback: str) -> str:
    if not url:
        return fallback
    host = (urlparse(url).hostname or "").strip().lower()
    if host.startswith("www."):
        host = host[4:]
    return host or fallback


def classify_scholarly_source(
    domain: str, source_type: str, work_type: str
) -> SourceCategory:
    low_dom = domain.lower()
    if source_type.lower() == "repository":
        return "INTERNET"
    if work_type.lower() in _INTERNET_WORK_TYPES:
        return "INTERNET"
    if any(hint in low_dom for hint in _INTERNET_DOMAIN_HINTS):
        return "INTERNET"
    return "PUBLICATION"


def _as_list(value: object) -> list[Any]:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]


def _extract_dollar_texts(value: object) -> list[str]:
    texts: list[str] = []
    for item in _as_list(value):
        if isinstance(item, dict):
            raw = item.get("$")
            if isinstance(raw, str) and raw.strip():
                texts.append(raw.strip())
        elif isinstance(item, str) and item.strip():
            texts.append(item.strip())
    return texts


def _safe_https_pdf_url(candidate: object) -> str | None:
    if not isinstance(candidate, str):
        return None
    cleaned = candidate.strip()
    if cleaned.startswith("https://") and len(cleaned) <= 1000:
        return cleaned
    return None


def _looks_like_pdf_url(url: str) -> bool:
    low = url.lower()
    return (
        low.endswith(".pdf")
        or "/article/download/" in low
        or "/bitstream/" in low
        or "/download/" in low
        or "pdf" in low.split("?")[0].split("/")[-1]
    )


def parse_openalex_works(payload: object) -> list[CorpusCandidate]:
    results = payload.get("results", []) if isinstance(payload, dict) else []
    found: list[CorpusCandidate] = []
    for work in results:
        if not isinstance(work, dict):
            continue
        work_id = str(work.get("id", ""))
        if not work_id:
            continue
        title = str(work.get("display_name") or work.get("title") or "").strip()
        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
        combined = f"{title}. {abstract}".strip() if abstract else title
        if len(combined.split()) < 6:
            continue

        primary_loc = work.get("primary_location")
        best_oa = work.get("best_oa_location")
        oa_obj = work.get("open_access")
        landing_url = ""
        source_type = ""
        oa_pdf_url: str | None = None

        if isinstance(primary_loc, dict):
            landing_url = str(
                primary_loc.get("landing_page_url")
                or primary_loc.get("pdf_url")
                or ""
            ).strip()
            oa_pdf_url = _safe_https_pdf_url(primary_loc.get("pdf_url"))
            src_obj = primary_loc.get("source")
            if isinstance(src_obj, dict):
                source_type = str(src_obj.get("type") or "")

        if oa_pdf_url is None and isinstance(best_oa, dict):
            oa_pdf_url = _safe_https_pdf_url(best_oa.get("pdf_url"))
        if oa_pdf_url is None and isinstance(oa_obj, dict):
            raw_oa = _safe_https_pdf_url(oa_obj.get("oa_url"))
            if raw_oa and _looks_like_pdf_url(raw_oa):
                oa_pdf_url = raw_oa

        if len(combined.split()) < 8 and oa_pdf_url is None:
            continue

        doi_url = str(work.get("doi") or "").strip()
        best_url = landing_url or oa_pdf_url or doi_url or work_id
        host = safe_hostname(best_url, "openalex.org")
        work_type = str(work.get("type") or "")
        category = classify_scholarly_source(host, source_type, work_type)
        short_id = work_id.rstrip("/").split("/")[-1]
        found.append(
            CorpusCandidate(
                corpus_id=f"oa-{short_id}",
                title=title or "OpenAlex Scholarly Record",
                domain=host,
                source_category=category,
                source_url=best_url,
                full_text=combined,
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_crossref_items(payload: object) -> list[CorpusCandidate]:
    msg = payload.get("message", {}) if isinstance(payload, dict) else {}
    items = msg.get("items", []) if isinstance(msg, dict) else []
    found: list[CorpusCandidate] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        doi = str(item.get("DOI") or "").strip()
        titles = item.get("title")
        title = (
            str(titles[0]).strip()
            if isinstance(titles, list) and titles
            else ""
        )
        abstract = clean_jats_xml(item.get("abstract"))
        containers = item.get("container-title")
        venue = (
            str(containers[0]).strip()
            if isinstance(containers, list) and containers
            else ""
        )
        combined = (
            f"{title}. {abstract}" if abstract else f"{title}. {venue}"
        ).strip()
        if not doi or len(combined.split()) < 8:
            continue

        res_url = ""
        res_obj = item.get("resource")
        if isinstance(res_obj, dict):
            prim = res_obj.get("primary")
            if isinstance(prim, dict):
                res_url = str(prim.get("URL") or "").strip()
        item_url = res_url or str(item.get("URL") or "").strip()
        oa_pdf_url: str | None = None
        for lnk in _as_list(item.get("link")):
            if isinstance(lnk, dict) and lnk.get("URL"):
                ctype = str(lnk.get("content-type") or "").lower()
                u = _safe_https_pdf_url(lnk.get("URL"))
                if u and ("pdf" in ctype or _looks_like_pdf_url(u)):
                    oa_pdf_url = u
                    break
        host = safe_hostname(item_url, "doi.org")
        work_type = str(item.get("type") or "")
        category = classify_scholarly_source(host, "", work_type)
        cid_hash = hashlib.blake2b(doi.encode("utf-8"), digest_size=6).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"cr-{cid_hash}",
                title=title or f"Crossref DOI {doi}",
                domain=host,
                source_category=category,
                source_url=item_url or f"https://doi.org/{doi}",
                full_text=combined,
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_crossref_single_work(payload: object) -> list[CorpusCandidate]:
    """Parse Crossref /works/{doi} single-work response into CorpusCandidate."""
    msg = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(msg, dict):
        return []
    return parse_crossref_items({"message": {"items": [msg]}})


def parse_datacite_single_work(payload: object) -> list[CorpusCandidate]:
    """Parse DataCite /dois/{doi} single-work response into CorpusCandidate."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return []
    return parse_datacite_items({"data": [data]})


def parse_europepmc_results(payload: object) -> list[CorpusCandidate]:
    """Parse Europe PMC core JSON payload (high-limit keyless abstracts + OA PDFs)."""
    rlist = payload.get("resultList") if isinstance(payload, dict) else None
    rows = rlist.get("result", []) if isinstance(rlist, dict) else []
    if not isinstance(rows, list):
        return []
    found: list[CorpusCandidate] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = clean_jats_xml(row.get("title"))
        abstract = clean_jats_xml(row.get("abstractText"))
        combined = f"{title}. {abstract}".strip() if abstract else title
        if len(combined.split()) < 8:
            continue
        doi = str(row.get("doi") or "").strip()
        pmcid = str(row.get("pmcid") or "").strip()
        best_url = ""
        oa_pdf_url: str | None = None
        ft_wrap = row.get("fullTextUrlList")
        ft_list = (
            ft_wrap.get("fullTextUrl", []) if isinstance(ft_wrap, dict) else []
        )
        for ft in _as_list(ft_list):
            if not isinstance(ft, dict):
                continue
            u = str(ft.get("url") or "").strip()
            if not u.startswith("https://"):
                continue
            if not best_url:
                best_url = u
            doc_style = str(ft.get("documentStyle") or "").lower()
            avail = str(ft.get("availability") or "").lower()
            if oa_pdf_url is None and doc_style == "pdf" and "open" in avail:
                oa_pdf_url = u
        if not best_url:
            if doi:
                best_url = f"https://doi.org/{doi}"
            elif pmcid:
                best_url = f"https://europepmc.org/article/PMC/{pmcid}"
            else:
                best_url = "https://europepmc.org"
        host = safe_hostname(best_url, "europepmc.org")
        pub_type = str(row.get("pubType") or "")
        category = classify_scholarly_source(host, "journal", pub_type)
        key_seed = doi or pmcid or best_url or title
        cid_hash = hashlib.blake2b(
            key_seed.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"epmc-{cid_hash}",
                title=title or "Europe PMC Scholarly Article",
                domain=host,
                source_category=category,
                source_url=best_url,
                full_text=combined[:5000],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_doaj_results(payload: object) -> list[CorpusCandidate]:
    """Parse DOAJ article search payload (massive Indonesian SINTA/OJS coverage)."""
    results = payload.get("results", []) if isinstance(payload, dict) else []
    found: list[CorpusCandidate] = []
    for row in results:
        if not isinstance(row, dict):
            continue
        bib = row.get("bibjson")
        if not isinstance(bib, dict):
            continue
        title = clean_jats_xml(bib.get("title"))
        abstract = clean_jats_xml(bib.get("abstract"))
        combined = f"{title}. {abstract}".strip() if abstract else title
        if len(combined.split()) < 8:
            continue

        best_url = ""
        oa_pdf_url: str | None = None
        for lnk in _as_list(bib.get("link")):
            if isinstance(lnk, dict) and lnk.get("url"):
                u = str(lnk["url"]).strip()
                if not best_url:
                    best_url = u
                ctype = str(lnk.get("content_type") or "").lower()
                if oa_pdf_url is None and u.startswith("https://"):
                    if ctype == "pdf" or _looks_like_pdf_url(u):
                        oa_pdf_url = u
        if not best_url:
            for ident in _as_list(bib.get("identifier")):
                if (
                    isinstance(ident, dict)
                    and str(ident.get("type") or "").lower() == "doi"
                    and ident.get("id")
                ):
                    best_url = f"https://doi.org/{str(ident['id']).strip()}"
                    break

        host = safe_hostname(best_url, "doaj.org")
        category = classify_scholarly_source(host, "journal", "article")
        key_seed = best_url or title
        cid_hash = hashlib.blake2b(
            key_seed.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"doaj-{cid_hash}",
                title=title or "DOAJ Open-Access Article",
                domain=host,
                source_category=category,
                source_url=best_url or "https://doaj.org",
                full_text=combined[:4500],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def _extract_openaire_url(result_obj: dict[str, Any]) -> tuple[str, str]:
    children = result_obj.get("children")
    if isinstance(children, dict):
        for inst in _as_list(children.get("instance")):
            if not isinstance(inst, dict):
                continue
            hosted = inst.get("hostedby")
            src_type = ""
            if isinstance(hosted, dict):
                h_name = str(hosted.get("@name") or "").lower()
                if any(
                    k in h_name
                    for k in ("repository", "eprint", "dspace", "digilib", "archive")
                ):
                    src_type = "repository"
            for wr in _as_list(inst.get("webresource")):
                if isinstance(wr, dict):
                    urls = _extract_dollar_texts(wr.get("url"))
                    for u in urls:
                        if u.startswith(("http://", "https://")):
                            return (u, src_type)
    for pid in _as_list(result_obj.get("pid")):
        if (
            isinstance(pid, dict)
            and str(pid.get("@classid") or "").lower() == "doi"
            and pid.get("$")
        ):
            return (f"https://doi.org/{str(pid['$']).strip()}", "")
    return ("", "")


def parse_openaire_results(payload: object) -> list[CorpusCandidate]:
    """Parse OpenAIRE Graph JSON harvesting university OAI-PMH repositories."""
    if not isinstance(payload, dict):
        return []
    resp = payload.get("response")
    if not isinstance(resp, dict):
        return []
    res_wrap = resp.get("results")
    if not isinstance(res_wrap, dict):
        return []
    rows = _as_list(res_wrap.get("result"))
    found: list[CorpusCandidate] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        meta = item.get("metadata")
        if not isinstance(meta, dict):
            continue
        ent = meta.get("oaf:entity")
        if not isinstance(ent, dict):
            continue
        res_obj = ent.get("oaf:result")
        if not isinstance(res_obj, dict):
            continue

        titles = _extract_dollar_texts(res_obj.get("title"))
        descs = _extract_dollar_texts(res_obj.get("description"))
        title = clean_jats_xml(titles[0]) if titles else ""
        abstract = clean_jats_xml(" ".join(descs[:2])) if descs else ""
        combined = f"{title}. {abstract}".strip() if abstract else title
        if len(combined.split()) < 8:
            continue

        best_url, src_type = _extract_openaire_url(res_obj)
        oa_pdf_url = (
            best_url
            if best_url.startswith("https://") and _looks_like_pdf_url(best_url)
            else None
        )
        host = safe_hostname(best_url, "explore.openaire.eu")
        rtype_obj = res_obj.get("resourcetype")
        work_type = (
            str(rtype_obj.get("@classid") or "")
            if isinstance(rtype_obj, dict)
            else ""
        )
        category = classify_scholarly_source(host, src_type, work_type)
        key_seed = best_url or title
        cid_hash = hashlib.blake2b(
            key_seed.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"oaire-{cid_hash}",
                title=title or "OpenAIRE Repository Record",
                domain=host,
                source_category=category,
                source_url=best_url or "https://explore.openaire.eu",
                full_text=combined[:4500],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_datacite_items(payload: object) -> list[CorpusCandidate]:
    """Parse DataCite REST API /dois payload (Zenodo, OSF, institutional repos)."""
    rows = payload.get("data", []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        return []
    found: list[CorpusCandidate] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes")
        if not isinstance(attrs, dict):
            continue
        doi = str(attrs.get("doi") or row.get("id") or "").strip()
        titles_raw = attrs.get("titles")
        title = ""
        if isinstance(titles_raw, list):
            for t in titles_raw:
                if isinstance(t, dict) and t.get("title"):
                    title = clean_jats_xml(t["title"])
                    if title:
                        break
        descs_raw = attrs.get("descriptions")
        desc_parts: list[str] = []
        if isinstance(descs_raw, list):
            for d in descs_raw[:2]:
                if isinstance(d, dict) and d.get("description"):
                    txt = clean_jats_xml(d["description"])
                    if txt:
                        desc_parts.append(txt)
        abstract = " ".join(desc_parts).strip()
        combined = f"{title}. {abstract}".strip() if abstract else title
        if len(combined.split()) < 8:
            continue

        raw_url = str(attrs.get("url") or "").strip()
        best_url = raw_url or (f"https://doi.org/{doi}" if doi else "")
        if not best_url:
            continue
        host = safe_hostname(best_url, "datacite.org")
        types_obj = attrs.get("types")
        work_type = (
            str(types_obj.get("resourceTypeGeneral") or "")
            if isinstance(types_obj, dict)
            else ""
        )
        category = classify_scholarly_source(host, "repository", work_type)
        oa_pdf_url = (
            best_url
            if best_url.startswith("https://") and _looks_like_pdf_url(best_url)
            else None
        )
        key_seed = doi or best_url
        cid_hash = hashlib.blake2b(
            key_seed.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"dc-{cid_hash}",
                title=title or f"DataCite Record {doi}",
                domain=host,
                source_category=category,
                source_url=best_url,
                full_text=combined[:4500],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_wikipedia_pages(
    payload: object, *, lang: str, host: str
) -> list[CorpusCandidate]:
    eq = payload.get("query", {}) if isinstance(payload, dict) else {}
    pages = eq.get("pages", {}) if isinstance(eq, dict) else {}
    if not isinstance(pages, dict):
        return []
    found: list[CorpusCandidate] = []
    for pid, pdata in pages.items():
        if not isinstance(pdata, dict):
            continue
        ptitle = str(pdata.get("title") or "").strip()
        extract = str(pdata.get("extract") or "").strip()
        combined = f"{ptitle}. {extract}".strip()
        if len(combined.split()) < 10:
            continue
        found.append(
            CorpusCandidate(
                corpus_id=f"wiki-{lang}-{pid}",
                title=f"{ptitle} (Wikipedia {lang.upper()})",
                domain=host,
                source_category="INTERNET",
                source_url=f"https://{host}/?curid={pid}",
                full_text=combined[:10000],
            )
        )
    return found


def parse_core_results(payload: object) -> list[CorpusCandidate]:
    """Parse CORE API v3 works payload (repository full-text + OA PDFs)."""
    rows = payload.get("results", []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        return []
    found: list[CorpusCandidate] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = clean_jats_xml(row.get("title"))
        abstract = clean_jats_xml(row.get("abstract"))
        full_raw = row.get("fullText")
        full_clean = (
            " ".join(str(full_raw).split())[:20_000]
            if isinstance(full_raw, str) and full_raw.strip()
            else ""
        )
        body = full_clean if len(full_clean) > len(abstract) else abstract
        combined = f"{title}. {body}".strip() if body else title
        if len(combined.split()) < 8:
            continue

        oa_pdf_url = _safe_https_pdf_url(row.get("downloadUrl"))
        best_url = oa_pdf_url or ""
        for u in _as_list(row.get("sourceFulltextUrls")):
            if isinstance(u, str) and u.startswith("https://"):
                if not best_url:
                    best_url = u.strip()
                if oa_pdf_url is None and _looks_like_pdf_url(u):
                    oa_pdf_url = u.strip()
        if not best_url:
            for lnk in _as_list(row.get("links")):
                if isinstance(lnk, dict) and isinstance(lnk.get("url"), str):
                    u_str = lnk["url"].strip()
                    if u_str.startswith("https://"):
                        best_url = u_str
                        break
        doi = str(row.get("doi") or "").strip()
        if not best_url and doi:
            best_url = f"https://doi.org/{doi}"
        if not best_url:
            core_id = str(row.get("id") or "").strip()
            best_url = (
                f"https://core.ac.uk/works/{core_id}"
                if core_id
                else "https://core.ac.uk"
            )

        host = safe_hostname(best_url, "core.ac.uk")
        doc_type = str(row.get("documentType") or "")
        category = classify_scholarly_source(host, "repository", doc_type)
        key_seed = str(row.get("id") or doi or best_url or title)
        cid_hash = hashlib.blake2b(
            key_seed.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"core-{cid_hash}",
                title=title or "CORE Open-Access Record",
                domain=host,
                source_category=category,
                source_url=best_url,
                full_text=combined[:20_000],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_semantic_scholar_results(payload: object) -> list[CorpusCandidate]:
    """Parse Semantic Scholar Graph API /paper/search payload."""
    rows = payload.get("data", []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        return []
    found: list[CorpusCandidate] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = clean_jats_xml(row.get("title"))
        abstract = clean_jats_xml(row.get("abstract"))
        combined = f"{title}. {abstract}".strip() if abstract else title
        if len(combined.split()) < 8:
            continue

        oa_obj = row.get("openAccessPdf")
        oa_pdf_url = (
            _safe_https_pdf_url(oa_obj.get("url"))
            if isinstance(oa_obj, dict)
            else None
        )
        ext_ids = row.get("externalIds")
        doi = (
            str(ext_ids.get("DOI") or "").strip()
            if isinstance(ext_ids, dict)
            else ""
        )
        raw_url = str(row.get("url") or "").strip()
        best_url = (
            (f"https://doi.org/{doi}" if doi else "")
            or oa_pdf_url
            or raw_url
            or "https://www.semanticscholar.org"
        )
        host = safe_hostname(best_url, "semanticscholar.org")
        pub_types = _as_list(row.get("publicationTypes"))
        work_type = str(pub_types[0]) if pub_types else "article"
        category = classify_scholarly_source(host, "journal", work_type)
        paper_id = str(row.get("paperId") or doi or best_url or title)
        cid_hash = hashlib.blake2b(
            paper_id.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"s2-{cid_hash}",
                title=title or "Semantic Scholar Record",
                domain=host,
                source_category=category,
                source_url=best_url,
                full_text=combined[:6000],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_arxiv_atom(xml_text: str) -> list[CorpusCandidate]:
    """Parse arXiv Atom XML feed safely into CorpusCandidates."""
    if not xml_text or len(xml_text) > 1_000_000 or "<feed" not in xml_text:
        return []
    try:
        root = ET.fromstring(xml_text)  # noqa: S314
    except ET.ParseError:
        return []
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    found: list[CorpusCandidate] = []
    for entry in root.findall("atom:entry", ns):
        entry_id = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        title = " ".join(
            (entry.findtext("atom:title", default="", namespaces=ns) or "").split()
        )
        summary = " ".join(
            (entry.findtext("atom:summary", default="", namespaces=ns) or "").split()
        )
        combined = f"{title}. {summary}".strip() if summary else title
        if not entry_id or len(combined.split()) < 8:
            continue
        https_id = entry_id.replace("http://arxiv.org/", "https://arxiv.org/")
        oa_pdf_url: str | None = None
        for lnk in entry.findall("atom:link", ns):
            if lnk.attrib.get("title") == "pdf" or (
                lnk.attrib.get("type") == "application/pdf"
            ):
                href = lnk.attrib.get("href", "").strip()
                if href.startswith("http://arxiv.org/"):
                    href = "https://" + href[len("http://") :]
                oa_pdf_url = _safe_https_pdf_url(href)
                break
        cid_hash = hashlib.blake2b(
            https_id.encode("utf-8"), digest_size=6
        ).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"arxiv-{cid_hash}",
                title=title or "arXiv Preprint",
                domain="arxiv.org",
                source_category="INTERNET",
                source_url=https_id,
                full_text=combined[:6000],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def parse_web_search_items(
    rows: list[Any],
    *,
    provider_prefix: str,
    url_key: str = "url",
    title_key: str = "title",
    snippet_key: str = "snippet",
) -> list[CorpusCandidate]:
    """Generic parser for Serper, Google CSE, SearXNG, Brave, and Tavily results."""
    found: list[CorpusCandidate] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        r_url = str(row.get(url_key) or "").strip()
        r_title = clean_jats_xml(row.get(title_key))
        r_desc = clean_jats_xml(row.get(snippet_key))
        combined = f"{r_title}. {r_desc}".strip() if r_desc else r_title
        if not r_url.startswith(("https://", "http://")) or len(combined.split()) < 8:
            continue
        oa_pdf_url = (
            r_url
            if r_url.startswith("https://") and _looks_like_pdf_url(r_url)
            else None
        )
        cid = hashlib.blake2b(r_url.encode("utf-8"), digest_size=6).hexdigest()
        found.append(
            CorpusCandidate(
                corpus_id=f"web-{provider_prefix}-{cid}",
                title=r_title or safe_hostname(r_url, "web"),
                domain=safe_hostname(r_url, "web"),
                source_category="INTERNET",
                source_url=r_url,
                full_text=combined[:6000],
                oa_pdf_url=oa_pdf_url,
            )
        )
    return found


def dedupe_corpus_candidates(
    candidates: list[CorpusCandidate],
) -> list[CorpusCandidate]:
    """Deduplicate cross-API records while preserving richer full_text/oa_pdf_url."""
    out: list[CorpusCandidate] = []
    idx_by_id: dict[str, int] = {}
    idx_by_dom_title: dict[tuple[str, str], int] = {}
    idx_by_hash: dict[str, int] = {}

    for cand in candidates:
        norm_title = _NON_ALNUM_RE.sub(" ", cand.title.lower()).strip()[:80]
        dom_key = (cand.domain.lower(), norm_title)
        content_sig = hashlib.blake2b(
            _NON_ALNUM_RE.sub(" ", cand.full_text.lower()).strip()[:500].encode(),
            digest_size=8,
        ).hexdigest()

        dup_idx = idx_by_id.get(cand.corpus_id)
        if dup_idx is None and norm_title:
            dup_idx = idx_by_dom_title.get(dom_key)
        if dup_idx is None:
            dup_idx = idx_by_hash.get(content_sig)

        if dup_idx is not None:
            existing = out[dup_idx]
            merged_pdf = existing.oa_pdf_url or cand.oa_pdf_url
            merged_text = (
                cand.full_text
                if len(cand.full_text) > len(existing.full_text)
                else existing.full_text
            )
            if (
                merged_pdf != existing.oa_pdf_url
                or merged_text != existing.full_text
            ):
                out[dup_idx] = CorpusCandidate(
                    corpus_id=existing.corpus_id,
                    title=existing.title,
                    domain=existing.domain,
                    source_category=existing.source_category,
                    source_url=existing.source_url,
                    full_text=merged_text,
                    oa_pdf_url=merged_pdf,
                )
            continue

        pos = len(out)
        out.append(cand)
        idx_by_id[cand.corpus_id] = pos
        if norm_title:
            idx_by_dom_title[dom_key] = pos
        idx_by_hash[content_sig] = pos
    return out
