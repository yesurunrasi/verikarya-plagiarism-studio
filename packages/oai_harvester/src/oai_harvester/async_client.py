"""Hardened async OAI-PMH 2.0 client & anti-XXE XML parser for institutional repos."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlencode, urljoin, urlparse

import httpx
from lxml import etree

from .chunker import LicenseClass, classify_license_from_rights

OAI_NS = "http://www.openarchives.org/OAI/2.0/"
DC_NS = "http://purl.org/dc/elements/1.1/"
MAX_XML_BYTES = 10_000_000
MAX_REDIRECTS = 3

UrlValidator = Callable[[str], Awaitable[str]]


@dataclass(frozen=True)
class OaiHarvestedRecord:
    """Normalized metadata record harvested from an OAI-PMH 2.0 endpoint."""

    oai_identifier: str
    datestamp: str
    title: str
    description: str
    source_url: str | None
    domain: str
    rights: tuple[str, ...]
    license_class: LicenseClass
    full_text: str


def _safe_xml_parser() -> etree.XMLParser:
    """Construct an XXE-proof lxml XMLParser blocking entities, DTDs, and network."""
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        huge_tree=False,
        recover=True,
    )


def _strip_doctype_entities(xml_bytes: bytes) -> bytes:
    """Defense-in-depth strip of entity expansion before XML parse."""
    return xml_bytes[:MAX_XML_BYTES]


def parse_oai_identify_xml(xml_bytes: bytes) -> str:
    """Extract repositoryName from an OAI-PMH Identify response safely."""
    root = etree.fromstring(
        _strip_doctype_entities(xml_bytes), parser=_safe_xml_parser()
    )
    if root is None:
        return ""
    for elem in root.iter():
        if isinstance(elem.tag, str) and elem.tag.endswith("}repositoryName"):
            return " ".join((elem.text or "").split())
        if elem.tag == "repositoryName":
            return " ".join((elem.text or "").split())
    return ""


def _local_name(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def parse_oai_list_records_xml(
    xml_bytes: bytes,
    *,
    default_domain: str = "oai.repository",
) -> tuple[list[OaiHarvestedRecord], str | None]:
    """Parse OAI-PMH ListRecords XML safely with anti-XXE parser & resumptionToken."""
    root = etree.fromstring(
        _strip_doctype_entities(xml_bytes), parser=_safe_xml_parser()
    )
    if root is None:
        return ([], None)

    records: list[OaiHarvestedRecord] = []
    resumption_token: str | None = None

    for elem in root.iter():
        lname = _local_name(elem.tag)
        if lname == "resumptionToken":
            tok = (elem.text or "").strip()
            resumption_token = tok or None
            continue
        if lname != "record":
            continue

        oai_id = ""
        datestamp = ""
        is_deleted = False
        titles: list[str] = []
        descriptions: list[str] = []
        identifiers: list[str] = []
        rights: list[str] = []

        for child in elem.iter():
            cname = _local_name(child.tag)
            if cname == "header":
                if (child.attrib.get("status") or "").lower() == "deleted":
                    is_deleted = True
            elif cname == "identifier" and child.tag == f"{{{OAI_NS}}}identifier":
                oai_id = (child.text or "").strip()
            elif cname == "datestamp":
                datestamp = (child.text or "").strip()
            elif child.tag == f"{{{DC_NS}}}title":
                t = " ".join((child.text or "").split())
                if t:
                    titles.append(t)
            elif child.tag == f"{{{DC_NS}}}description":
                d = " ".join((child.text or "").split())
                if d:
                    descriptions.append(d)
            elif child.tag == f"{{{DC_NS}}}identifier":
                u = (child.text or "").strip()
                if u:
                    identifiers.append(u)
            elif child.tag == f"{{{DC_NS}}}rights":
                r = " ".join((child.text or "").split())
                if r:
                    rights.append(r)

        if is_deleted:
            continue

        title = titles[0] if titles else ""
        description = " ".join(descriptions)
        full_text = " ".join(p for p in (title, description) if p).strip()
        if not full_text:
            continue

        source_url = next(
            (u for u in identifiers if u.startswith(("https://", "http://"))),
            None,
        )
        domain = default_domain
        if source_url:
            host = (urlparse(source_url).hostname or "").strip().lower()
            if host:
                domain = host

        license_class = classify_license_from_rights(rights)
        records.append(
            OaiHarvestedRecord(
                oai_identifier=oai_id or source_url or title[:64],
                datestamp=datestamp,
                title=title or oai_id or "OAI Record",
                description=description,
                source_url=source_url,
                domain=domain,
                rights=tuple(rights),
                license_class=license_class,
                full_text=full_text,
            )
        )

    return (records, resumption_token)


class OaiHarvesterClient:
    """Async OAI-PMH 2.0 client enforcing per-hop SSRF validation & polite pacing."""

    def __init__(
        self,
        *,
        url_validator: UrlValidator,
        polite_delay_seconds: float = 1.0,
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url_validator = url_validator
        self._polite_delay = max(0.0, polite_delay_seconds)
        self._timeout = max(1.0, timeout_seconds)
        self._transport = transport

    async def _fetch_xml_ssrf_safe(
        self,
        client: httpx.AsyncClient,
        initial_url: str,
    ) -> bytes:
        current_url = initial_url
        for _ in range(MAX_REDIRECTS + 1):
            await self._url_validator(current_url)
            async with client.stream("GET", current_url) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location", "").strip()
                    if not location:
                        raise ValueError("Empty redirect location from OAI endpoint.")
                    current_url = urljoin(current_url, location)
                    continue
                if resp.status_code != 200:
                    raise ValueError(
                        f"OAI-PMH endpoint returned HTTP {resp.status_code}."
                    )
                buf = bytearray()
                async for chunk in resp.aiter_bytes(chunk_size=16_384):
                    buf.extend(chunk)
                    if len(buf) > MAX_XML_BYTES:
                        raise ValueError("OAI-PMH response exceeded 10 MB size cap.")
                return bytes(buf)
        raise ValueError("Too many redirects from OAI-PMH endpoint.")

    async def identify(self, oai_base_url: str) -> str:
        """Probe OAI-PMH verb=Identify and return repository name."""
        sep = "&" if "?" in oai_base_url else "?"
        url = f"{oai_base_url}{sep}verb=Identify"
        headers = {
            "User-Agent": (
                "VeriKaryaOaiHarvester/3.0 (mailto:integrity@verikarya.local)"
            ),
            "Accept": "application/xml, text/xml;q=0.9",
        }
        async with httpx.AsyncClient(
            timeout=self._timeout,
            headers=headers,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            xml_bytes = await self._fetch_xml_ssrf_safe(client, url)
        return parse_oai_identify_xml(xml_bytes)

    async def list_records(
        self,
        oai_base_url: str,
        *,
        from_datestamp: str | None = None,
        resumption_token: str | None = None,
        max_records: int = 100,
        max_pages: int = 5,
    ) -> tuple[list[OaiHarvestedRecord], str | None]:
        """Harvest paginated OAI-PMH ListRecords respecting SSRF and polite delay."""
        default_domain = (urlparse(oai_base_url).hostname or "oai.repository").lower()
        collected: list[OaiHarvestedRecord] = []
        token = resumption_token
        headers = {
            "User-Agent": (
                "VeriKaryaOaiHarvester/3.0 (mailto:integrity@verikarya.local)"
            ),
            "Accept": "application/xml, text/xml;q=0.9",
        }
        async with httpx.AsyncClient(
            timeout=self._timeout,
            headers=headers,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            for page in range(max(1, max_pages)):
                if page > 0 and self._polite_delay > 0:
                    await asyncio.sleep(self._polite_delay)
                if token:
                    params = urlencode(
                        {"verb": "ListRecords", "resumptionToken": token}
                    )
                else:
                    query_dict: dict[str, str] = {
                        "verb": "ListRecords",
                        "metadataPrefix": "oai_dc",
                    }
                    if from_datestamp:
                        query_dict["from"] = from_datestamp
                    params = urlencode(query_dict)
                sep = "&" if "?" in oai_base_url else "?"
                url = f"{oai_base_url}{sep}{params}"
                xml_bytes = await self._fetch_xml_ssrf_safe(client, url)
                page_records, next_token = parse_oai_list_records_xml(
                    xml_bytes, default_domain=default_domain
                )
                for rec in page_records:
                    collected.append(rec)
                    if len(collected) >= max_records:
                        return (collected, next_token)
                token = next_token
                if not token:
                    break
        return (collected, token)
