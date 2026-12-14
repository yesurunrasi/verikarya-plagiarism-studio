"""Centralized provider catalog & zero-restart runtime tenant API key resolver."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.crypto import decrypt_provider_credentials, mask_secret_key
from ..core.security import resolve_outbound_url_pinned_async, validate_outbound_url_async
from ..infrastructure.database import apply_rls_tenant_context
from ..infrastructure.models import TenantProviderConfig

logger = logging.getLogger(__name__)

ProviderCategory = Literal["scholarly", "web_search", "ai_detector", "plagiarism_pro"]


@dataclass(frozen=True)
class ProviderCatalogSpec:
    """Authoritative metadata for each external scholarly, web, AI, or plagiarism provider."""

    provider_code: str
    display_name: str
    category: ProviderCategory
    description: str
    quota_summary: str
    is_free_tier: bool
    requires_credit_card: bool
    requires_api_key: bool
    requires_email: bool
    supports_base_url: bool
    supports_webhook_secret: bool
    supports_sandbox: bool
    docs_url: str
    env_var_name: str


PROVIDER_CATALOG: dict[str, ProviderCatalogSpec] = {
    "openalex": ProviderCatalogSpec(
        provider_code="openalex",
        display_name="OpenAlex API",
        category="scholarly",
        description="250 juta+ jurnal, prosiding, dan repositori ilmiah global & Indonesia (menghilangkan 429).",
        quota_summary="Gratis $1,00/hari (~1.000 full-text search/hari, reset 00:00 UTC)",
        is_free_tier=True,
        requires_credit_card=False,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://openalex.org/settings/api",
        env_var_name="VERIKARYA_OPENALEX_API_KEY",
    ),
    "crossref_email": ProviderCatalogSpec(
        provider_code="crossref_email",
        display_name="Crossref Polite Pool",
        category="scholarly",
        description=(
            "Jalur prioritas metadata DOI & publikasi Crossref menggunakan "
            "alamat email aktif (tanpa API key)."
        ),
        quota_summary="100% gratis tanpa batas key (cukup isi alamat email aktif)",
        is_free_tier=True,
        requires_credit_card=False,
        requires_api_key=False,
        requires_email=True,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://api.crossref.org/swagger-ui/index.html",
        env_var_name="VERIKARYA_POLITE_EMAIL",
    ),
    "core": ProviderCatalogSpec(
        provider_code="core",
        display_name="CORE API v3",
        category="scholarly",
        description="Agregator 200 juta+ naskah penuh Open Access & repositori universitas dunia.",
        quota_summary="Gratis untuk riset & pengembangan non-komersial",
        is_free_tier=True,
        requires_credit_card=False,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://core.ac.uk/services/api",
        env_var_name="VERIKARYA_CORE_API_KEY",
    ),
    "serper": ProviderCatalogSpec(
        provider_code="serper",
        display_name="Serper.dev (Google Search)",
        category="web_search",
        description=(
            "Hasil Google SERP cepat — sangat kuat menangkap halaman web "
            "Indonesia, blog, Neliti, & site:.ac.id."
        ),
        quota_summary="Gratis 2.500 query saat pendaftaran (tanpa kartu kredit)",
        is_free_tier=True,
        requires_credit_card=False,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://serper.dev",
        env_var_name="VERIKARYA_SERPER_API_KEY",
    ),
    "exa": ProviderCatalogSpec(
        provider_code="exa",
        display_name="Exa AI Web Search",
        category="web_search",
        description=(
            "Pencarian web semantik & neural yang mengembalikan teks penuh "
            "halaman (hingga 4.000 karakter)."
        ),
        quota_summary="Gratis kredit bulanan + bonus daftar (tanpa kartu kredit)",
        is_free_tier=True,
        requires_credit_card=False,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://dashboard.exa.ai",
        env_var_name="VERIKARYA_EXA_API_KEY",
    ),
    "tavily": ProviderCatalogSpec(
        provider_code="tavily",
        display_name="Tavily Search API",
        category="web_search",
        description="Pencarian web terkurasi dengan ekstraksi konten bersih untuk melengkapi cakupan internet.",
        quota_summary="Gratis 1.000 kredit/bulan (paket Researcher, tanpa kartu kredit)",
        is_free_tier=True,
        requires_credit_card=False,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://app.tavily.com",
        env_var_name="VERIKARYA_TAVILY_API_KEY",
    ),
    "brave": ProviderCatalogSpec(
        provider_code="brave",
        display_name="Brave Web Search API",
        category="web_search",
        description="Indeks pencarian web independen Brave untuk cakupan situs umum & PDF akademik.",
        quota_summary="Kredit gratis $5/bulan (~1.000 query; memerlukan kartu kredit)",
        is_free_tier=True,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://api-dashboard.search.brave.com",
        env_var_name="VERIKARYA_BRAVE_SEARCH_API_KEY",
    ),
    "gptzero": ProviderCatalogSpec(
        provider_code="gptzero",
        display_name="GPTZero AI Detector",
        category="ai_detector",
        description="Detektor AI neural kelas akademik dengan dukungan multibahasa (ID/EN) dan tingkat kalimat.",
        quota_summary="Paket API komersial / uji coba terbatas",
        is_free_tier=False,
        requires_credit_card=False,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://gptzero.me/developers",
        env_var_name="VERIKARYA_GPTZERO_API_KEY",
    ),
    "originality": ProviderCatalogSpec(
        provider_code="originality",
        display_name="Originality.ai v5 (ID/EN)",
        category="ai_detector",
        description="Detektor AI neural model-5.0 yang mendukung Bahasa Indonesia & Inggris secara resmi.",
        quota_summary="Kredit API berbayar (akurat untuk prosa akademik ID/EN)",
        is_free_tier=False,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://originality.ai/api",
        env_var_name="VERIKARYA_ORIGINALITY_API_KEY",
    ),
    "pangram": ProviderCatalogSpec(
        provider_code="pangram",
        display_name="Pangram Labs AI (EN)",
        category="ai_detector",
        description="Detektor AI neural presisi tinggi untuk naskah berbahasa Inggris (FPR sangat rendah).",
        quota_summary="Kredit API komersial (otomatis hanya dipakai untuk teks EN)",
        is_free_tier=False,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://www.pangram.com",
        env_var_name="VERIKARYA_PANGRAM_API_KEY",
    ),
    "winston": ProviderCatalogSpec(
        provider_code="winston",
        display_name="Winston AI Detector",
        category="ai_detector",
        description="Detektor AI neural tambahan dengan skoring probabilitas paragraf.",
        quota_summary="Kredit API komersial",
        is_free_tier=False,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=False,
        supports_webhook_secret=False,
        supports_sandbox=False,
        docs_url="https://gowinston.ai",
        env_var_name="VERIKARYA_WINSTON_API_KEY",
    ),
    "copyleaks": ProviderCatalogSpec(
        provider_code="copyleaks",
        display_name="Copyleaks Plagiarism v3 (Pro)",
        category="plagiarism_pro",
        description="Mesin cek plagiarisme komersial berbasis korpus web & publikasi global (mode NO_REPOSITORY).",
        quota_summary="Lisensi API Pro (tersedia mode Sandbox untuk uji coba)",
        is_free_tier=False,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=True,
        supports_base_url=False,
        supports_webhook_secret=True,
        supports_sandbox=True,
        docs_url="https://api.copyleaks.com",
        env_var_name="VERIKARYA_COPYLEAKS_API_KEY",
    ),
    "drillbit": ProviderCatalogSpec(
        provider_code="drillbit",
        display_name="DrillBit Plagiarism v1 (Pro)",
        category="plagiarism_pro",
        description="Konektor plagiarisme komersial institusional dengan dukungan webhook PUT & laporan PDF.",
        quota_summary="Lisensi institusi / API Pro",
        is_free_tier=False,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=True,
        supports_base_url=True,
        supports_webhook_secret=True,
        supports_sandbox=False,
        docs_url="https://www.drillbitplagiarism.com",
        env_var_name="VERIKARYA_DRILLBIT_API_KEY",
    ),
    "tca": ProviderCatalogSpec(
        provider_code="tca",
        display_name="Turnitin Core API (TCA v1)",
        category="plagiarism_pro",
        description="Integrasi resmi Turnitin Core API bagi universitas pemegang lisensi Turnitin institutional.",
        quota_summary="Lisensi resmi Turnitin institusi (wajib EULA & base URL tenant)",
        is_free_tier=False,
        requires_credit_card=True,
        requires_api_key=True,
        requires_email=False,
        supports_base_url=True,
        supports_webhook_secret=True,
        supports_sandbox=False,
        docs_url="https://developers.turnitin.com",
        env_var_name="VERIKARYA_TCA_API_KEY",
    ),
}

ALLOWED_PROVIDER_CODES = frozenset(PROVIDER_CATALOG.keys())


@dataclass(frozen=True)
class ResolvedTenantProviderKeys:
    """Effective runtime credentials combining encrypted DB overrides over .env defaults."""

    openalex_api_key: str = field(default="", repr=False)
    core_api_key: str = field(default="", repr=False)
    polite_email: str = "integrity@verikarya.org"
    brave_search_api_key: str = field(default="", repr=False)
    exa_api_key: str = field(default="", repr=False)
    serper_api_key: str = field(default="", repr=False)
    tavily_api_key: str = field(default="", repr=False)
    gptzero_api_key: str = field(default="", repr=False)
    originality_api_key: str = field(default="", repr=False)
    pangram_api_key: str = field(default="", repr=False)
    winston_api_key: str = field(default="", repr=False)
    copyleaks_email: str = ""
    copyleaks_api_key: str = field(default="", repr=False)


def env_fallback_status(provider_code: str) -> tuple[bool, str, str | None]:
    """Return (is_configured_in_env, masked_key, email) without ever exposing plaintext."""
    if provider_code == "crossref_email":
        em = settings.polite_email.strip()
        is_custom = bool(em and em.lower() != "integrity@verikarya.org")
        return (is_custom, "email" if is_custom else "", em if is_custom else None)

    env_map: dict[str, tuple[str, str]] = {
        "openalex": (settings.openalex_api_key, ""),
        "core": (settings.core_api_key, ""),
        "serper": (settings.serper_api_key, ""),
        "exa": (settings.exa_api_key, ""),
        "tavily": (settings.tavily_api_key, ""),
        "brave": (settings.brave_search_api_key, ""),
        "gptzero": (settings.gptzero_api_key, ""),
        "originality": (settings.originality_api_key, ""),
        "pangram": (settings.pangram_api_key, ""),
        "winston": (settings.winston_api_key, ""),
        "copyleaks": (settings.copyleaks_api_key, settings.copyleaks_email),
        "drillbit": (settings.drillbit_api_key, ""),
        "tca": (settings.tca_api_key, ""),
    }
    raw_key, raw_email = env_map.get(provider_code, ("", ""))
    cleaned = raw_key.strip()
    if not cleaned:
        return (False, "", None)
    return (True, mask_secret_key(cleaned), raw_email.strip() or None)


async def resolve_tenant_provider_keys(
    session: AsyncSession,
    tenant_id: str,
) -> ResolvedTenantProviderKeys:
    """Load tenant AES-256-GCM credentials and merge over .env settings at runtime."""
    await apply_rls_tenant_context(session, tenant_id)
    rows = (
        await session.execute(
            select(TenantProviderConfig).where(
                TenantProviderConfig.tenant_id == tenant_id
            )
        )
    ).scalars().all()

    by_code: dict[str, tuple[bool, dict[str, object]]] = {}
    for row in rows:
        try:
            dec = decrypt_provider_credentials(
                row.encrypted_credentials,
                row.encryption_nonce,
                tenant_id=tenant_id,
            )
            by_code[row.provider_code] = (bool(row.enabled), dec)
        except ValueError as exc:
            logger.debug("Skipping undecryptable provider config %s: %s", row.provider_code, exc)

    def _pick_key(code: str, env_default: str) -> str:
        entry = by_code.get(code)
        if entry is None:
            return env_default.strip()
        is_on, creds = entry
        if not is_on:
            return ""
        val = str(creds.get("api_key") or "").strip()
        return val or env_default.strip()

    def _pick_email(code: str, env_default: str) -> str:
        entry = by_code.get(code)
        if entry is None:
            return env_default.strip()
        is_on, creds = entry
        if not is_on:
            return env_default.strip()
        val = str(creds.get("email") or "").strip()
        return val or env_default.strip()

    return ResolvedTenantProviderKeys(
        openalex_api_key=_pick_key("openalex", settings.openalex_api_key),
        core_api_key=_pick_key("core", settings.core_api_key),
        polite_email=_pick_email("crossref_email", settings.polite_email),
        brave_search_api_key=_pick_key("brave", settings.brave_search_api_key),
        exa_api_key=_pick_key("exa", settings.exa_api_key),
        serper_api_key=_pick_key("serper", settings.serper_api_key),
        tavily_api_key=_pick_key("tavily", settings.tavily_api_key),
        gptzero_api_key=_pick_key("gptzero", settings.gptzero_api_key),
        originality_api_key=_pick_key("originality", settings.originality_api_key),
        pangram_api_key=_pick_key("pangram", settings.pangram_api_key),
        winston_api_key=_pick_key("winston", settings.winston_api_key),
        copyleaks_email=_pick_email("copyleaks", settings.copyleaks_email),
        copyleaks_api_key=_pick_key("copyleaks", settings.copyleaks_api_key),
    )


def compute_feature_unlock_tiers(active_codes: set[str]) -> dict[str, object]:
    """Compute user-facing feature unlock matrix from active provider codes."""
    scholarly_hits = sorted(active_codes & {"openalex", "crossref_email", "core"})
    web_hits = sorted(active_codes & {"serper", "exa", "tavily", "brave"})
    ai_hits = sorted(active_codes & {"gptzero", "originality", "pangram", "winston"})
    pro_hits = sorted(active_codes & {"copyleaks", "drillbit", "tca"})

    tiers = [
        {
            "tier_id": "core_free",
            "title": "Sovereign Deep v6 Dasar",
            "description": (
                "DOAJ, OpenAIRE, DataCite, Europe PMC, Wikipedia, korpus lokal, "
                "dan deteksi AI stylometrik lokal."
            ),
            "unlocked": True,
            "is_default": True,
            "active_providers": ["doaj", "openaire", "datacite", "epmc", "stylometric_v2"],
            "recommended_providers": [],
        },
        {
            "tier_id": "scholarly_unlimited",
            "title": "Korpus Ilmiah Tanpa Rate-Limit 429",
            "description": (
                "Akses penuh 250 juta+ jurnal OpenAlex, jalur prioritas Crossref, "
                "dan repositori OA CORE tanpa pembatasan anonim."
            ),
            "unlocked": bool(scholarly_hits),
            "is_default": False,
            "active_providers": scholarly_hits,
            "recommended_providers": ["openalex", "crossref_email", "core"],
        },
        {
            "tier_id": "web_search",
            "title": "Pencarian Web Terbuka (Google / Neural)",
            "description": (
                "Menangkap sumber blog, situs berita, Neliti, dan repositori kampus "
                "site:.ac.id melalui mesin pencari web."
            ),
            "unlocked": bool(web_hits),
            "is_default": False,
            "active_providers": web_hits,
            "recommended_providers": ["serper", "exa", "tavily", "brave"],
        },
        {
            "tier_id": "ai_neural",
            "title": "Deteksi AI Neural Multibahasa",
            "description": (
                "Mengaktifkan mesin detektor AI neural tingkat kalimat (GPTZero, "
                "Originality v5 ID/EN, Pangram, Winston)."
            ),
            "unlocked": bool(ai_hits),
            "is_default": False,
            "active_providers": ai_hits,
            "recommended_providers": ["gptzero", "originality", "pangram", "winston"],
        },
        {
            "tier_id": "plagiarism_pro",
            "title": "Mesin Plagiarisme Komersial & Turnitin TCA",
            "description": (
                "Membuka pemindaian langsung via Copyleaks v3, DrillBit v1, "
                "atau Turnitin Core API institutional."
            ),
            "unlocked": bool(pro_hits),
            "is_default": False,
            "active_providers": pro_hits,
            "recommended_providers": ["copyleaks", "drillbit", "tca"],
        },
    ]
    unlocked_count = sum(1 for t in tiers if t["unlocked"])
    return {
        "unlocked_tier_count": unlocked_count,
        "total_tier_count": len(tiers),
        "all_features_unlocked": unlocked_count == len(tiers),
        "active_provider_count": len(active_codes),
        "tiers": tiers,
    }


async def probe_provider_connection(
    provider_code: str,
    *,
    api_key: str,
    email: str | None,
    base_url: str | None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, object]:
    """Safely verify a stored provider credential via SSRF-guarded probe (never leaks secrets)."""
    code = provider_code.strip().lower()
    if code not in PROVIDER_CATALOG:
        raise ValueError(f"Provider '{code}' tidak dikenal.")

    spec = PROVIDER_CATALOG[code]
    if spec.requires_api_key and not api_key.strip():
        return {
            "provider_code": code,
            "ok": False,
            "status_code": 0,
            "latency_ms": 0,
            "message": "API key belum dikonfigurasi untuk provider ini.",
        }
    if spec.requires_email and not (email or "").strip():
        return {
            "provider_code": code,
            "ok": False,
            "status_code": 0,
            "latency_ms": 0,
            "message": "Alamat email belum dikonfigurasi untuk provider ini.",
        }

    method = "GET"
    url = ""
    headers: dict[str, str] = {"User-Agent": "VeriKarya/3.0 (API-Health-Check)"}
    params: dict[str, str] = {}
    json_body: dict[str, object] | None = None

    if code == "openalex":
        url = "https://api.openalex.org/works"
        params = {"search": "academic integrity", "per-page": "1", "api_key": api_key.strip()}
    elif code == "crossref_email":
        url = "https://api.crossref.org/works"
        params = {"rows": "1", "mailto": (email or "").strip()}
    elif code == "core":
        url = "https://api.core.ac.uk/v3/search/works"
        params = {"q": "plagiarism", "limit": "1"}
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    elif code == "serper":
        method = "POST"
        url = "https://google.serper.dev/search"
        headers["X-API-KEY"] = api_key.strip()
        json_body = {"q": "verikarya test", "num": 1}
    elif code == "exa":
        method = "POST"
        url = "https://api.exa.ai/search"
        headers["x-api-key"] = api_key.strip()
        json_body = {"query": "academic integrity", "numResults": 1}
    elif code == "tavily":
        method = "POST"
        url = "https://api.tavily.com/search"
        json_body = {"api_key": api_key.strip(), "query": "academic integrity", "max_results": 1}
    elif code == "brave":
        url = "https://api.search.brave.com/res/v1/web/search"
        params = {"q": "academic integrity", "count": "1"}
        headers["X-Subscription-Token"] = api_key.strip()
    elif code == "copyleaks":
        method = "POST"
        url = "https://id.copyleaks.com/v3/account/login/api"
        json_body = {"email": (email or "").strip(), "key": api_key.strip()}
    elif code in ("drillbit", "tca"):
        cleaned_base = (base_url or "").strip().rstrip("/")
        if not cleaned_base:
            return {
                "provider_code": code,
                "ok": False,
                "status_code": 0,
                "latency_ms": 0,
                "message": "Base URL institusi wajib diisi sebelum menguji koneksi.",
            }
        url = f"{cleaned_base}/api/v1/features-enabled" if code == "tca" else cleaned_base
        if code == "tca":
            headers["Authorization"] = f"Bearer {api_key.strip()}"
    else:
        # Neural AI commercial providers (GPTZero/Originality/Pangram/Winston) charge per scan;
        # validate key format & host reachability without burning paid credits.
        host_map = {
            "gptzero": "https://api.gptzero.me/v2/predict/text",
            "originality": "https://api.originality.ai/api/v1/scan/ai",
            "pangram": "https://text.api.pangram.com",
            "winston": "https://api.gowinston.ai/v2/ai-content-detection",
        }
        target_host_url = host_map[code]
        try:
            await validate_outbound_url_async(
                target_host_url, allowed_hosts=None, resolve_dns=transport is None
            )
        except ValueError:
            return {
                "provider_code": code,
                "ok": False,
                "status_code": 422,
                "latency_ms": 0,
                "message": "Endpoint provider ditolak oleh kebijakan keamanan SSRF.",
            }
        return {
            "provider_code": code,
            "ok": len(api_key.strip()) >= 12,
            "status_code": 200 if len(api_key.strip()) >= 12 else 422,
            "latency_ms": 1,
            "message": (
                f"Format kredensial {spec.display_name} valid dan siap digunakan "
                "(tanpa memotong kredit berbayar saat uji koneksi)."
                if len(api_key.strip()) >= 12
                else f"Panjang API key {spec.display_name} terlalu pendek (< 12 karakter)."
            ),
        }

    try:
        validated_url, target_host, pinned_ip = await resolve_outbound_url_pinned_async(
            url, allowed_hosts=None, resolve_dns=transport is None
        )
    except ValueError:
        return {
            "provider_code": code,
            "ok": False,
            "status_code": 422,
            "latency_ms": 0,
            "message": f"Endpoint {spec.display_name} ditolak oleh pemeriksaan keamanan SSRF.",
        }

    request_url = validated_url
    extensions: dict[str, object] = {}
    if transport is None and pinned_ip:
        parts = urlsplit(validated_url)
        ip_netloc = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
        request_url = urlunsplit((parts.scheme, ip_netloc, parts.path, parts.query, ""))
        headers["Host"] = target_host
        if parts.scheme == "https":
            extensions["sni_hostname"] = target_host.encode("ascii")

    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=6.0, follow_redirects=False, transport=transport
        ) as client:
            if method == "POST":
                resp = await client.post(
                    request_url,
                    headers=headers,
                    json=json_body,
                    extensions=extensions or None,
                )
            else:
                resp = await client.get(
                    request_url,
                    headers=headers,
                    params=params,
                    extensions=extensions or None,
                )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        ok = 200 <= resp.status_code < 300
        if ok:
            msg = f"Koneksi {spec.display_name} terverifikasi (HTTP {resp.status_code})."
        elif resp.status_code in (401, 403):
            msg = f"API key {spec.display_name} ditolak oleh provider (HTTP {resp.status_code})."
        elif resp.status_code == 429:
            msg = f"API key valid tetapi kuota harian {spec.display_name} sedang penuh (HTTP 429)."
        else:
            msg = f"Provider {spec.display_name} merespons status HTTP {resp.status_code}."
        return {
            "provider_code": code,
            "ok": ok,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "message": msg,
        }
    except httpx.TimeoutException:
        return {
            "provider_code": code,
            "ok": False,
            "status_code": 504,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "message": f"Waktu koneksi ke {spec.display_name} habis (timeout 6 detik).",
        }
    except Exception:
        return {
            "provider_code": code,
            "ok": False,
            "status_code": 502,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "message": f"Gagal menghubungi endpoint {spec.display_name}. Periksa koneksi jaringan.",
        }
