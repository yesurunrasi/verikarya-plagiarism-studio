"""Hexagonal port contracts for external Pro plagiarism engines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol

from similarity_core.models import SourceCategory

ExternalProviderCode = Literal["copyleaks", "drillbit", "tca"]


@dataclass(frozen=True)
class ExternalSourceHit:
    """One normalized matched source returned by an external plagiarism API."""

    external_source_id: str
    title: str
    domain: str
    source_category: SourceCategory
    source_url: str | None
    matched_words: int
    excerpt: str = ""


@dataclass(frozen=True)
class ExternalSubmissionHandle:
    """Async job reference returned when submitting a document externally."""

    provider_code: ExternalProviderCode
    external_scan_id: str
    status: str = "SUBMITTED"


@dataclass(frozen=True)
class ExternalNormalizedResult:
    """Provider-agnostic normalized webhook/poll result."""

    provider_code: ExternalProviderCode
    external_scan_id: str
    overall_similarity_pct: int
    matched_words: int
    total_words: int
    sources: tuple[ExternalSourceHit, ...] = ()
    report_pdf_url: str | None = None


class SimilarityProviderPort(Protocol):
    """Port interface implemented by CopyleaksV3Adapter and DrillBitV1Adapter."""

    async def submit_document(
        self,
        *,
        scan_id: str,
        filename: str,
        content_bytes: bytes,
        webhook_url: str,
        webhook_token: str,
        deposit_policy: str = "NO_REPOSITORY",
    ) -> ExternalSubmissionHandle: ...

    def normalize_webhook_payload(
        self, payload: dict[str, Any]
    ) -> ExternalNormalizedResult: ...
