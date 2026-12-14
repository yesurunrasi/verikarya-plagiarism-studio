"""Typed application configuration with fail-closed production secret enforcement."""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# services/api/src/verikarya_api/core/config.py -> parents[5] == monorepo root
REPO_ROOT = Path(__file__).resolve().parents[5]
for _pkg in (
    "similarity_core",
    "citation_auditor",
    "turnitin_pdf",
    "tca_adapter",
    "ai_detector",
    "oai_harvester",
    "external_plagiarism",
):
    _src = str(REPO_ROOT / "packages" / _pkg / "src")
    if _src not in sys.path:
        sys.path.insert(0, _src)

_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)
_DEFAULT_DB_PATH = (
    REPO_ROOT / "services" / "api" / "data" / "verikarya.db"
).as_posix()
_DEV_KMS_KEY_FILE = REPO_ROOT / "services" / "api" / "data" / ".dev_kms.key"
_DEV_BRIDGE_SECRET_FILE = (
    REPO_ROOT / "services" / "api" / "data" / ".dev_bridge.secret"
)


def _load_or_create_dev_secret(path: Path) -> str:
    """Persist gitignored local dev secret so restarts keep encrypted keys & bridge intact."""
    try:
        if path.exists():
            saved = path.read_text(encoding="utf-8").strip()
            if len(saved) >= 32:
                return saved
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = secrets.token_urlsafe(48)
        path.write_text(fresh, encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return fresh
    except OSError:
        return secrets.token_urlsafe(48)


_WEAK_SECRET_MARKERS = ("change_me", "replace_me", "example", "placeholder", "default_secret")


def _assert_strong_production_secret(env_name: str, raw_value: str) -> str:
    cleaned = raw_value.strip()
    if len(cleaned) < 32:
        raise ValueError(
            f"{env_name} (>=32 chars) is mandatory when VERIKARYA_ENV=production."
        )
    lower = cleaned.lower()
    if any(marker in lower for marker in _WEAK_SECRET_MARKERS):
        raise ValueError(
            f"{env_name} still contains a public template placeholder; generate a random CSPRNG secret."
        )
    if len(set(cleaned)) < 10:
        raise ValueError(
            f"{env_name} has insufficient entropy for VERIKARYA_ENV=production."
        )
    return cleaned


class Settings(BaseSettings):
    """Environment-driven settings for VeriKarya v3.0 API & Taskiq Workers."""

    model_config = SettingsConfigDict(
        env_prefix="VERIKARYA_",
        env_file=(
            str(REPO_ROOT / "services" / "api" / ".env"),
            str(REPO_ROOT / ".env"),
        ),
        extra="ignore",
    )

    env: str = Field(default="development")
    database_url: str = Field(
        default=f"sqlite+aiosqlite:///{_DEFAULT_DB_PATH}", repr=False
    )
    storage_dir: Path = Field(
        default=REPO_ROOT / "services" / "api" / "data" / "uploads"
    )
    jwt_secret: str = Field(default="", repr=False)
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=60)
    kms_master_key: str = Field(default="", repr=False)
    auth_bridge_secret: str = Field(default="", repr=False)
    enable_demo_auth: bool = Field(default=True)

    # Dual-Redis: redis_url (LRU cache/rate-limit) vs redis_queue_url (noeviction Taskiq & security)
    redis_url: str = Field(default="", repr=False)
    redis_queue_url: str = Field(default="", repr=False)

    # Optional S3 / MinIO / R2 object storage
    s3_endpoint_url: str = Field(default="")
    s3_bucket: str = Field(default="")
    s3_access_key: str = Field(default="", repr=False)
    s3_secret_key: str = Field(default="", repr=False)
    s3_region: str = Field(default="us-east-1")

    # Official Turnitin Core API (TCA v1)
    tca_webhook_secret: str = Field(default="", repr=False)
    tca_base_url: str = Field(default="")
    tca_api_key: str = Field(default="", repr=False)
    tca_integration_name: str = Field(default="VeriKarya")
    tca_integration_version: str = Field(default="6.0.0")

    # External Plagiarism Commercial Pro Connectors (Copyleaks v3 & DrillBit v1)
    copyleaks_email: str = Field(default="")
    copyleaks_api_key: str = Field(default="", repr=False)
    copyleaks_webhook_token: str = Field(default="", repr=False)
    copyleaks_sandbox: bool = Field(default=False)
    drillbit_base_url: str = Field(default="")
    drillbit_api_key: str = Field(default="", repr=False)
    drillbit_webhook_token: str = Field(default="", repr=False)

    # Scholarly & Web Search Retrieval Providers (v3.0 Sovereign Deep v6)
    openalex_api_key: str = Field(default="", repr=False)
    core_api_key: str = Field(default="", repr=False)
    semantic_scholar_api_key: str = Field(default="", repr=False)
    allow_noncommercial_s2: bool = Field(default=False)
    polite_email: str = Field(default="integrity@verikarya.org")
    brave_search_api_key: str = Field(default="", repr=False)
    exa_api_key: str = Field(default="", repr=False)
    tavily_api_key: str = Field(default="", repr=False)
    serper_api_key: str = Field(default="", repr=False)
    searxng_base_url: str = Field(default="")
    max_web_queries: int = Field(default=36)
    retrieval_budget_seconds: float = Field(default=95.0)
    allow_http_id_academic_repos: bool = Field(default=False)

    # AI Writing Detection Providers (Language-Aware Routing)
    enable_ai_detection: bool = Field(default=True)
    ai_provider: str = Field(default="auto")
    gptzero_api_key: str = Field(default="", repr=False)
    pangram_api_key: str = Field(default="", repr=False)
    originality_api_key: str = Field(default="", repr=False)
    sapling_api_key: str = Field(default="", repr=False)
    winston_api_key: str = Field(default="", repr=False)

    # Feature flags
    enable_live_external_apis: bool = Field(default=True)
    enable_oa_pdf_hydration: bool = Field(default=True)
    enable_web_html_hydration: bool = Field(default=True)
    enable_docx_to_pdf: bool = Field(default=False)
    enable_semantic_l2_l3: bool = Field(default=False)

    # Edge security & CORS
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000"
    )
    trusted_proxies: str = Field(default="127.0.0.1,::1")
    public_web_url: str = Field(default="http://localhost:3000")
    rate_limit_requests: int = Field(default=120)
    rate_limit_window_seconds: int = Field(default=60)

    @model_validator(mode="after")
    def _enforce_secret_hygiene(self) -> Settings:
        if self.is_production:
            jwt_s = _assert_strong_production_secret(
                "VERIKARYA_JWT_SECRET", self.jwt_secret
            )
            kms_s = _assert_strong_production_secret(
                "VERIKARYA_KMS_MASTER_KEY", self.kms_master_key
            )
            bridge_s = _assert_strong_production_secret(
                "VERIKARYA_AUTH_BRIDGE_SECRET", self.auth_bridge_secret
            )
            if len({jwt_s, kms_s, bridge_s}) < 3:
                raise ValueError(
                    "VERIKARYA_JWT_SECRET, VERIKARYA_KMS_MASTER_KEY, and "
                    "VERIKARYA_AUTH_BRIDGE_SECRET must be distinct values."
                )
            self.enable_demo_auth = False
            return self

        if not self.jwt_secret.strip():
            # Ephemeral CSPRNG key for local development only (never hardcoded)
            self.jwt_secret = _EPHEMERAL_DEV_SECRET
        if not self.kms_master_key.strip():
            self.kms_master_key = _load_or_create_dev_secret(_DEV_KMS_KEY_FILE)
        if not self.auth_bridge_secret.strip():
            self.auth_bridge_secret = _load_or_create_dev_secret(
                _DEV_BRIDGE_SECRET_FILE
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.env.strip().lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def trusted_proxy_set(self) -> frozenset[str]:
        return frozenset(
            p.strip() for p in self.trusted_proxies.split(",") if p.strip()
        )


settings = Settings()
