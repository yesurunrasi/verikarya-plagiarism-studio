"""Async OAI-PMH harvesting service & Taskiq worker task with SSRF & UU Hak Cipta guards."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from oai_harvester import OaiHarvesterClient
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import validate_outbound_url_async
from ..infrastructure.database import (
    AsyncSessionLocal,
    apply_rls_auth_lookup_context,
    apply_rls_tenant_context,
)
from ..infrastructure.models import OaiRepositoryRow
from ..repositories.corpus_repo import index_corpus_document
from .taskiq_broker import broker

logger = logging.getLogger(__name__)


async def harvest_oai_repository(
    session: AsyncSession,
    repo_id: str,
    *,
    tenant_id: str | None = None,
    max_records: int = 100,
    max_pages: int = 5,
    polite_delay_seconds: float = 1.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Harvest records from one registered OAI-PMH repo into corpus_documents & corpus_chunks."""
    if tenant_id:
        await apply_rls_tenant_context(session, tenant_id)
    else:
        await apply_rls_auth_lookup_context(session, mode="oai_harvester")

    stmt = select(OaiRepositoryRow).where(OaiRepositoryRow.id == repo_id)
    if tenant_id:
        stmt = stmt.where(
            or_(
                OaiRepositoryRow.tenant_id.is_(None),
                OaiRepositoryRow.tenant_id == tenant_id,
            )
        )
    repo = (await session.execute(stmt)).scalars().first()
    if repo is None:
        raise ValueError(f"OAI repository '{repo_id}' tidak ditemukan.")
    if not repo.enabled:
        return {
            "repo_id": repo.id,
            "harvested_count": 0,
            "total_indexed_docs": repo.total_indexed_docs,
            "last_datestamp": repo.last_datestamp,
            "status": "disabled",
        }

    allow_http_hosts: frozenset[str] | None = None
    if repo.allow_http_fallback and repo.domain.endswith((".ac.id", ".go.id")):
        allow_http_hosts = frozenset({repo.domain})

    async def _ssrf_guard(url: str) -> str:
        return await validate_outbound_url_async(
            url,
            allowed_hosts=None,
            allow_http_hosts=allow_http_hosts,
        )

    client = OaiHarvesterClient(
        url_validator=_ssrf_guard,
        polite_delay_seconds=polite_delay_seconds,
        transport=transport,
    )

    try:
        records, next_token = await client.list_records(
            repo.oai_base_url,
            from_datestamp=repo.last_datestamp,
            resumption_token=repo.last_resumption_token,
            max_records=max(1, min(max_records, 500)),
            max_pages=max(1, min(max_pages, 10)),
        )
    except Exception as exc:
        repo.last_error = str(exc)[:500]
        await session.commit()
        raise

    indexed_count = 0
    newest_datestamp = repo.last_datestamp
    for rec in records:
        if len(rec.full_text.split()) < 10:
            continue
        await index_corpus_document(
            session,
            tenant_id=repo.tenant_id,
            source_category="PUBLICATION",
            title=rec.title[:255],
            domain=rec.domain[:255],
            full_text=rec.full_text,
            source_url=rec.source_url,
            external_id=rec.oai_identifier[:128],
            license_class=rec.license_class,
            language_code="id" if rec.domain.endswith(".id") else "en",
        )
        indexed_count += 1
        if rec.datestamp and (
            newest_datestamp is None or rec.datestamp > newest_datestamp
        ):
            newest_datestamp = rec.datestamp

    repo.total_indexed_docs = int(repo.total_indexed_docs or 0) + indexed_count
    repo.last_datestamp = newest_datestamp
    repo.last_resumption_token = next_token
    repo.last_error = None
    repo.last_synced_at = datetime.now(UTC)
    await session.commit()

    return {
        "repo_id": repo.id,
        "harvested_count": indexed_count,
        "total_indexed_docs": repo.total_indexed_docs,
        "last_datestamp": repo.last_datestamp,
        "has_more": bool(next_token),
        "status": "completed",
    }


@broker.task(task_name="verikarya.harvest_oai_repository")
async def harvest_oai_repository_task(
    repo_id: str,
    tenant_id: str | None = None,
    max_records: int = 100,
) -> dict[str, Any]:
    """Taskiq background worker entry point for incremental OAI-PMH harvesting."""
    async with AsyncSessionLocal() as session:
        return await harvest_oai_repository(
            session,
            repo_id,
            tenant_id=tenant_id,
            max_records=max_records,
        )
