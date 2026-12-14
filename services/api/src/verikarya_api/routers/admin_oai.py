"""Admin endpoints for OAI-PMH campus repositories & KMS-encrypted provider credentials."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, status
from oai_harvester import INDONESIA_OAI_SEEDS, OaiHarvesterClient
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.crypto import (
    decrypt_provider_credentials,
    encrypt_provider_credentials,
    mask_secret_key,
)
from ..core.security import (
    AuthenticatedUser,
    require_reviewer_role,
    validate_outbound_url_async,
)
from ..infrastructure.database import apply_rls_tenant_context, get_db
from ..infrastructure.models import OaiRepositoryRow, TenantProviderConfig
from ..services import provider_config_service
from ..services.provider_config_service import (
    ALLOWED_PROVIDER_CODES,
    PROVIDER_CATALOG,
    compute_feature_unlock_tiers,
    env_fallback_status,
)
from ..workers.oai_tasks import harvest_oai_repository

router = APIRouter(prefix="/v1/admin", tags=["Admin"])
logger = logging.getLogger(__name__)
ALLOWED_SOFTWARE_TYPES = frozenset({"eprints", "dspace", "ojs", "custom"})


class ProviderConfigUpsertRequest(BaseModel):
    enabled: bool = True
    api_key: str = Field(default="", max_length=512)
    email: str | None = Field(default=None, max_length=255)
    base_url: str | None = Field(default=None, max_length=500)
    webhook_secret: str | None = Field(default=None, max_length=256)
    sandbox: bool = False


class ProviderConfigResponse(BaseModel):
    provider_code: str
    enabled: bool
    base_url: str | None
    key_masked: str
    email: str | None
    sandbox: bool
    updated_at: datetime


class ProviderCatalogItemResponse(BaseModel):
    provider_code: str
    display_name: str
    category: str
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
    source: str  # "tenant_db" | "env" | "unconfigured"
    enabled: bool
    key_masked: str
    email: str | None
    base_url: str | None
    sandbox: bool
    updated_at: datetime | None


class FeatureUnlockTierResponse(BaseModel):
    tier_id: str
    title: str
    description: str
    unlocked: bool
    is_default: bool
    active_providers: list[str]
    recommended_providers: list[str]


class FeatureUnlockSummaryResponse(BaseModel):
    unlocked_tier_count: int
    total_tier_count: int
    all_features_unlocked: bool
    active_provider_count: int
    tiers: list[FeatureUnlockTierResponse]


class ProviderProbeResponse(BaseModel):
    provider_code: str
    ok: bool
    status_code: int
    latency_ms: int
    message: str


class OaiRepositoryCreateRequest(BaseModel):
    name: str = Field(min_length=3, max_length=255)
    oai_base_url: str = Field(min_length=12, max_length=500)
    software_type: str = Field(default="eprints", max_length=32)
    allow_http_fallback: bool = False
    verify_identify: bool = True
    is_global: bool = False


class OaiRepositoryResponse(BaseModel):
    id: str
    name: str
    domain: str
    oai_base_url: str
    software_type: str
    allow_http_fallback: bool
    enabled: bool
    total_indexed_docs: int
    last_datestamp: str | None
    last_error: str | None
    last_synced_at: datetime | None
    created_at: datetime


def _provider_row_to_dto(
    row: TenantProviderConfig, *, key_masked: str | None = None
) -> ProviderConfigResponse:
    meta: dict[str, object] = {}
    try:
        parsed = json.loads(row.metadata_json or "{}")
        if isinstance(parsed, dict):
            meta = parsed
    except ValueError:
        meta = {}

    masked = key_masked or str(meta.get("key_masked") or "****")
    email_val = meta.get("email")
    return ProviderConfigResponse(
        provider_code=row.provider_code,
        enabled=row.enabled,
        base_url=row.base_url,
        key_masked=masked,
        email=str(email_val) if isinstance(email_val, str) else None,
        sandbox=bool(meta.get("sandbox", False)),
        updated_at=row.updated_at,
    )


def _oai_row_to_dto(row: OaiRepositoryRow) -> OaiRepositoryResponse:
    return OaiRepositoryResponse(
        id=row.id,
        name=row.name,
        domain=row.domain,
        oai_base_url=row.oai_base_url,
        software_type=row.software_type,
        allow_http_fallback=row.allow_http_fallback,
        enabled=row.enabled,
        total_indexed_docs=row.total_indexed_docs,
        last_datestamp=row.last_datestamp,
        last_error=row.last_error,
        last_synced_at=row.last_synced_at,
        created_at=row.created_at,
    )


@router.get("/providers", response_model=list[ProviderConfigResponse])
async def list_tenant_providers(
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> list[ProviderConfigResponse]:
    """List tenant external provider integrations with masked secrets only."""
    await apply_rls_tenant_context(session, current_user.tenant_id)
    stmt = (
        select(TenantProviderConfig)
        .where(TenantProviderConfig.tenant_id == current_user.tenant_id)
        .order_by(TenantProviderConfig.provider_code)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [_provider_row_to_dto(r) for r in rows]


@router.get("/providers/catalog", response_model=list[ProviderCatalogItemResponse])
async def list_provider_catalog(
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> list[ProviderCatalogItemResponse]:
    """Return full 14-provider catalog merged with tenant DB & masked .env status."""
    await apply_rls_tenant_context(session, current_user.tenant_id)
    rows = (
        await session.execute(
            select(TenantProviderConfig).where(
                TenantProviderConfig.tenant_id == current_user.tenant_id
            )
        )
    ).scalars().all()
    db_by_code = {r.provider_code: _provider_row_to_dto(r) for r in rows}

    catalog_items: list[ProviderCatalogItemResponse] = []
    for code, spec in PROVIDER_CATALOG.items():
        db_dto = db_by_code.get(code)
        if db_dto is not None:
            catalog_items.append(
                ProviderCatalogItemResponse(
                    provider_code=spec.provider_code,
                    display_name=spec.display_name,
                    category=spec.category,
                    description=spec.description,
                    quota_summary=spec.quota_summary,
                    is_free_tier=spec.is_free_tier,
                    requires_credit_card=spec.requires_credit_card,
                    requires_api_key=spec.requires_api_key,
                    requires_email=spec.requires_email,
                    supports_base_url=spec.supports_base_url,
                    supports_webhook_secret=spec.supports_webhook_secret,
                    supports_sandbox=spec.supports_sandbox,
                    docs_url=spec.docs_url,
                    env_var_name=spec.env_var_name,
                    source="tenant_db",
                    enabled=db_dto.enabled,
                    key_masked=db_dto.key_masked,
                    email=db_dto.email,
                    base_url=db_dto.base_url,
                    sandbox=db_dto.sandbox,
                    updated_at=db_dto.updated_at,
                )
            )
        else:
            # Security (H2): Never expose server operator .env emails/key suffixes to non-admin users
            if current_user.role == "admin":
                env_on, env_masked, env_email = env_fallback_status(code)
            else:
                env_on, env_masked, env_email = (False, "", None)
            catalog_items.append(
                ProviderCatalogItemResponse(
                    provider_code=spec.provider_code,
                    display_name=spec.display_name,
                    category=spec.category,
                    description=spec.description,
                    quota_summary=spec.quota_summary,
                    is_free_tier=spec.is_free_tier,
                    requires_credit_card=spec.requires_credit_card,
                    requires_api_key=spec.requires_api_key,
                    requires_email=spec.requires_email,
                    supports_base_url=spec.supports_base_url,
                    supports_webhook_secret=spec.supports_webhook_secret,
                    supports_sandbox=spec.supports_sandbox,
                    docs_url=spec.docs_url,
                    env_var_name=spec.env_var_name,
                    source="env" if env_on else "unconfigured",
                    enabled=env_on,
                    key_masked=env_masked,
                    email=env_email,
                    base_url=None,
                    sandbox=False,
                    updated_at=None,
                )
            )
    return catalog_items


@router.get("/providers/unlock-status", response_model=FeatureUnlockSummaryResponse)
async def get_provider_unlock_status(
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> FeatureUnlockSummaryResponse:
    """Return per-user workspace feature unlock tiers based on active custom/env API keys."""
    catalog = await list_provider_catalog(current_user=current_user, session=session)
    active_codes = {item.provider_code for item in catalog if item.enabled}
    summary = compute_feature_unlock_tiers(active_codes)
    return FeatureUnlockSummaryResponse.model_validate(summary)


@router.post("/providers/{provider_code}/test", response_model=ProviderProbeResponse)
async def test_tenant_provider_connection(
    provider_code: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> ProviderProbeResponse:
    """Test stored encrypted API credentials for this user's isolated workspace."""
    code = provider_code.strip().lower()
    if code not in ALLOWED_PROVIDER_CODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Provider '{code}' tidak didukung.",
        )

    await apply_rls_tenant_context(session, current_user.tenant_id)
    row = (
        await session.execute(
            select(TenantProviderConfig).where(
                TenantProviderConfig.tenant_id == current_user.tenant_id,
                TenantProviderConfig.provider_code == code,
            )
        )
    ).scalars().first()

    api_key = ""
    email: str | None = None
    base_url: str | None = None
    if row is not None:
        try:
            dec = decrypt_provider_credentials(
                row.encrypted_credentials,
                row.encryption_nonce,
                tenant_id=current_user.tenant_id,
            )
            api_key = str(dec.get("api_key") or "").strip()
            raw_em = str(dec.get("email") or "").strip()
            email = raw_em or None
            base_url = row.base_url
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Kredensial tersimpan tidak dapat didekripsi. Silakan simpan ulang API key.",
            ) from exc
    elif current_user.role == "admin":
        resolved = await provider_config_service.resolve_tenant_provider_keys(
            session, current_user.tenant_id
        )
        key_map = {
            "openalex": (resolved.openalex_api_key, None),
            "crossref_email": ("", resolved.polite_email),
            "core": (resolved.core_api_key, None),
            "serper": (resolved.serper_api_key, None),
            "exa": (resolved.exa_api_key, None),
            "tavily": (resolved.tavily_api_key, None),
            "brave": (resolved.brave_search_api_key, None),
            "gptzero": (resolved.gptzero_api_key, None),
            "originality": (resolved.originality_api_key, None),
            "pangram": (resolved.pangram_api_key, None),
            "winston": (resolved.winston_api_key, None),
            "copyleaks": (resolved.copyleaks_api_key, resolved.copyleaks_email or None),
        }
        api_key, email = key_map.get(code, ("", None))
    else:
        return ProviderProbeResponse(
            provider_code=code,
            ok=False,
            status_code=400,
            latency_ms=0,
            message="Simpan API key milik Anda terlebih dahulu sebelum menguji koneksi.",
        )

    result = await provider_config_service.probe_provider_connection(
        code, api_key=api_key, email=email, base_url=base_url
    )
    return ProviderProbeResponse.model_validate(result)


@router.delete("/providers/{provider_code}")
async def delete_tenant_provider(
    provider_code: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Delete a tenant's stored encrypted API credential."""
    code = provider_code.strip().lower()
    await apply_rls_tenant_context(session, current_user.tenant_id)
    existing = (
        await session.execute(
            select(TenantProviderConfig).where(
                TenantProviderConfig.tenant_id == current_user.tenant_id,
                TenantProviderConfig.provider_code == code,
            )
        )
    ).scalars().first()
    if existing is None:
        return {"deleted": False, "provider_code": code}
    await session.delete(existing)
    await session.commit()
    return {"deleted": True, "provider_code": code}


@router.post(
    "/providers/{provider_code}", response_model=ProviderConfigResponse
)
async def upsert_tenant_provider(
    provider_code: str,
    payload: ProviderConfigUpsertRequest,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> ProviderConfigResponse:
    """Encrypt and store per-tenant API credentials via AES-256-GCM (never echoes secret)."""
    code = provider_code.strip().lower()
    if code not in ALLOWED_PROVIDER_CODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Provider '{code}' tidak didukung.",
        )

    spec = PROVIDER_CATALOG[code]
    cleaned_base_url: str | None = None
    if payload.base_url and payload.base_url.strip():
        if not spec.supports_base_url:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Provider '{code}' tidak menggunakan base_url kustom.",
            )
        parsed_base = urlparse(payload.base_url.strip())
        if parsed_base.query or parsed_base.fragment:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="base_url tidak boleh mengandung query string atau fragment.",
            )
        try:
            cleaned_base_url = await validate_outbound_url_async(
                payload.base_url.strip(), allowed_hosts=None
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"base_url ditolak pemeriksaan keamanan SSRF: {exc}",
            ) from exc

    await apply_rls_tenant_context(session, current_user.tenant_id)
    existing = (
        await session.execute(
            select(TenantProviderConfig).where(
                TenantProviderConfig.tenant_id == current_user.tenant_id,
                TenantProviderConfig.provider_code == code,
            )
        )
    ).scalars().first()

    prev_secret_dict: dict[str, object] = {}
    if existing is not None:
        try:
            prev_secret_dict = decrypt_provider_credentials(
                existing.encrypted_credentials,
                existing.encryption_nonce,
                tenant_id=current_user.tenant_id,
            )
        except ValueError:
            prev_secret_dict = {}

    final_api_key = (
        payload.api_key.strip()
        if payload.api_key.strip()
        else str(prev_secret_dict.get("api_key") or "")
    )
    final_webhook_secret = (
        payload.webhook_secret.strip()
        if payload.webhook_secret is not None and payload.webhook_secret.strip()
        else str(prev_secret_dict.get("webhook_secret") or "")
    )
    final_email = (
        payload.email.strip()
        if payload.email is not None
        else (
            str(prev_secret_dict.get("email"))
            if prev_secret_dict.get("email")
            else None
        )
    )
    if spec.requires_api_key and not final_api_key and payload.enabled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="api_key wajib diisi saat mengaktifkan provider ini.",
        )
    if spec.requires_email and not final_email and payload.enabled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Alamat email wajib diisi saat mengaktifkan provider ini.",
        )

    secret_payload = {
        "api_key": final_api_key,
        "email": final_email or "",
        "webhook_secret": final_webhook_secret,
        "sandbox": payload.sandbox,
    }
    ciphertext, nonce = encrypt_provider_credentials(
        secret_payload, tenant_id=current_user.tenant_id
    )
    key_masked = (
        mask_secret_key(final_api_key)
        if final_api_key
        else ("email" if final_email else "****")
    )
    meta_json = json.dumps(
        {
            "key_masked": key_masked,
            "email": final_email,
            "sandbox": payload.sandbox,
            "has_webhook_secret": bool(final_webhook_secret),
        },
        ensure_ascii=False,
    )
    now = datetime.now(UTC)

    if existing is not None:
        existing.owner_user_id = current_user.user_id
        existing.enabled = payload.enabled
        if payload.base_url is not None:
            existing.base_url = cleaned_base_url
        existing.encrypted_credentials = ciphertext
        existing.encryption_nonce = nonce
        existing.metadata_json = meta_json
        existing.updated_at = now
        row = existing
    else:
        row = TenantProviderConfig(
            id=str(uuid.uuid4()),
            tenant_id=current_user.tenant_id,
            owner_user_id=current_user.user_id,
            provider_code=code,
            enabled=payload.enabled,
            base_url=cleaned_base_url,
            encrypted_credentials=ciphertext,
            encryption_nonce=nonce,
            key_version=1,
            metadata_json=meta_json,
            updated_at=now,
        )
        session.add(row)

    await session.commit()
    return _provider_row_to_dto(row, key_masked=key_masked)


@router.get("/oai-repositories", response_model=list[OaiRepositoryResponse])
async def list_oai_repositories(
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> list[OaiRepositoryResponse]:
    """List global and tenant-scoped OAI-PMH 2.0 campus repositories."""
    await apply_rls_tenant_context(session, current_user.tenant_id)
    stmt = (
        select(OaiRepositoryRow)
        .where(
            or_(
                OaiRepositoryRow.tenant_id.is_(None),
                OaiRepositoryRow.tenant_id == current_user.tenant_id,
            )
        )
        .order_by(desc(OaiRepositoryRow.created_at), desc(OaiRepositoryRow.id))
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [_oai_row_to_dto(r) for r in rows]


@router.post(
    "/oai-repositories",
    response_model=OaiRepositoryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_oai_repository(
    payload: OaiRepositoryCreateRequest,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> OaiRepositoryResponse:
    """Register an institutional OAI-PMH 2.0 endpoint after fail-closed SSRF checks."""
    sw = payload.software_type.strip().lower()
    if sw not in ALLOWED_SOFTWARE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="software_type harus salah satu dari: eprints, dspace, ojs, custom.",
        )

    raw_url = payload.oai_base_url.strip()
    parsed = urlparse(raw_url)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="URL OAI-PMH tidak memiliki host yang valid.",
        )

    allow_http_hosts: frozenset[str] | None = None
    if payload.allow_http_fallback and host.endswith((".ac.id", ".go.id")):
        allow_http_hosts = frozenset({host})

    try:
        validated_url = await validate_outbound_url_async(
            raw_url,
            allowed_hosts=None,
            allow_http_hosts=allow_http_hosts,
            resolve_dns=payload.verify_identify,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Endpoint OAI-PMH ditolak pemeriksaan keamanan SSRF: {exc}",
        ) from exc

    repo_name = payload.name.strip()
    if payload.verify_identify:
        async def _guard(u: str) -> str:
            return await validate_outbound_url_async(
                u, allowed_hosts=None, allow_http_hosts=allow_http_hosts
            )

        client = OaiHarvesterClient(url_validator=_guard, polite_delay_seconds=0.0)
        try:
            detected_name = await client.identify(validated_url)
            if detected_name and len(repo_name) < 5:
                repo_name = detected_name[:255]
        except Exception as exc:
            logger.warning("OAI-PMH Identify failed for %s: %s", host, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Verifikasi endpoint OAI-PMH Identify gagal dihubungi.",
            ) from exc

    await apply_rls_tenant_context(session, current_user.tenant_id)
    dup = (
        await session.execute(
            select(OaiRepositoryRow).where(
                OaiRepositoryRow.oai_base_url == validated_url
            )
        )
    ).scalars().first()
    if dup is not None:
        if dup.tenant_id is not None and dup.tenant_id != current_user.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Endpoint OAI-PMH tersebut sudah terdaftar pada institusi lain.",
            )
        return _oai_row_to_dto(dup)

    can_register_global = payload.is_global and current_user.role == "admin"
    row = OaiRepositoryRow(
        id=str(uuid.uuid4()),
        tenant_id=None if can_register_global else current_user.tenant_id,
        name=repo_name,
        domain=host,
        oai_base_url=validated_url,
        software_type=sw,
        allow_http_fallback=bool(allow_http_hosts),
        enabled=True,
    )
    session.add(row)
    await session.commit()
    return _oai_row_to_dto(row)


@router.post("/oai-repositories/seed-indonesia")
async def seed_indonesia_oai_repositories(
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Idempotently seed curated public Indonesian university OAI-PMH repositories (institutional roles only)."""
    if current_user.role not in ("instructor", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seed repositori global hanya dapat dijalankan oleh dosen atau admin institusi.",
        )
    await apply_rls_tenant_context(session, current_user.tenant_id)
    existing_urls = set(
        (
            await session.execute(select(OaiRepositoryRow.oai_base_url))
        ).scalars().all()
    )
    inserted = 0
    for seed in INDONESIA_OAI_SEEDS:
        if seed.oai_base_url in existing_urls:
            continue
        session.add(
            OaiRepositoryRow(
                id=str(uuid.uuid4()),
                tenant_id=None,
                name=seed.name,
                domain=seed.domain,
                oai_base_url=seed.oai_base_url,
                software_type=seed.software_type,
                allow_http_fallback=False,
                enabled=True,
            )
        )
        inserted += 1
    await session.commit()
    return {"inserted": inserted, "total_seeds": len(INDONESIA_OAI_SEEDS)}


@router.post("/oai-repositories/{repo_id}/harvest")
async def trigger_oai_harvest(
    repo_id: str,
    max_records: int = Query(default=50, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Trigger bounded incremental OAI-PMH harvest for a registered repository."""
    try:
        return await harvest_oai_repository(
            session,
            repo_id,
            tenant_id=current_user.tenant_id,
            max_records=max_records,
            max_pages=3,
            polite_delay_seconds=0.5,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except Exception as exc:
        logger.warning("OAI-PMH harvest failed for repo %s: %s", repo_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Panen OAI-PMH gagal menghubungi server repositori target.",
        ) from exc
