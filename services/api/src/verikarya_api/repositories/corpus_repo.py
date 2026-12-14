"""Multi-tenant corpus repository with strict tenant_id isolation & RLS."""

from __future__ import annotations

import asyncio
import hashlib
import json
import uuid

from oai_harvester.chunker import LicenseClass, chunk_text_for_corpus
from similarity_core.models import CorpusCandidate, SourceCategory
from similarity_core.winnowing import compute_winnowing_hashes
from similarity_core.zoning import tokenize_document
from sqlalchemy import case, desc, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from ..infrastructure.database import apply_rls_tenant_context
from ..infrastructure.models import CorpusChunkRow, CorpusDocument


def _compute_winnowing_json_sync(full_text: str) -> str:
    tokens = tokenize_document(full_text)
    hashes = [h for h, _ in compute_winnowing_hashes(tokens)]
    return json.dumps(hashes)


async def query_candidates_via_chunks(
    session: AsyncSession,
    *,
    tenant_id: str,
    query_hashes: set[int],
    exclude_submission_id: str | None = None,
    top_k: int = 60,
) -> list[CorpusCandidate]:
    """Query corpus candidates via indexed corpus_chunks (PG GIN array or SQLite overlap)."""
    if not query_hashes:
        return []
    await apply_rls_tenant_context(session, tenant_id)
    bind = session.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")

    doc_scores: dict[str, int] = {}
    if dialect_name == "postgresql":
        hash_list = sorted(query_hashes)[:1024]
        sql = text(
            "SELECT corpus_doc_id, COUNT(*) AS hit_chunks "
            "FROM corpus_chunks "
            "WHERE (tenant_id IS NULL OR tenant_id = :tid) "
            "  AND winnowing_hashes && CAST(:hashes AS BIGINT[]) "
            "GROUP BY corpus_doc_id "
            "ORDER BY hit_chunks DESC "
            "LIMIT :lim"
        )
        rows = (
            await session.execute(
                sql, {"tid": tenant_id, "hashes": hash_list, "lim": top_k}
            )
        ).all()
        for doc_id, score in rows:
            doc_scores[str(doc_id)] = int(score or 1)
    else:
        chunk_stmt = (
            select(
                CorpusChunkRow.corpus_doc_id,
                CorpusChunkRow.winnowing_hashes_json,
            )
            .where(
                or_(
                    CorpusChunkRow.tenant_id.is_(None),
                    CorpusChunkRow.tenant_id == tenant_id,
                )
            )
            .limit(4000)
        )
        chunk_rows = (await session.execute(chunk_stmt)).all()
        for doc_id, raw_hashes in chunk_rows:
            try:
                parsed = json.loads(raw_hashes or "[]")
                overlap = sum(
                    1
                    for h in parsed
                    if isinstance(h, int) and h in query_hashes
                )
            except (ValueError, TypeError):
                overlap = 0
            if overlap > 0:
                key = str(doc_id)
                doc_scores[key] = doc_scores.get(key, 0) + overlap

    if not doc_scores:
        return []

    ranked_ids = [
        doc_id
        for doc_id, _ in sorted(
            doc_scores.items(), key=lambda x: x[1], reverse=True
        )[:top_k]
    ]
    filters = [
        CorpusDocument.id.in_(ranked_ids),
        or_(
            CorpusDocument.tenant_id.is_(None),
            CorpusDocument.tenant_id == tenant_id,
        ),
    ]
    if exclude_submission_id:
        filters.append(
            or_(
                CorpusDocument.source_submission_id.is_(None),
                CorpusDocument.source_submission_id != exclude_submission_id,
            )
        )
    stmt = (
        select(CorpusDocument)
        .options(defer(CorpusDocument.winnowing_hashes_json))
        .where(*filters)
    )
    docs = (await session.execute(stmt)).scalars().all()
    order_map = {doc_id: idx for idx, doc_id in enumerate(ranked_ids)}
    docs_sorted = sorted(docs, key=lambda d: order_map.get(d.id, 999999))
    return [
        CorpusCandidate(
            corpus_id=row.id,
            title=row.title,
            domain=row.domain,
            source_category=row.source_category,  # type: ignore[arg-type]
            source_url=row.source_url,
            full_text=row.full_text,
        )
        for row in docs_sorted
    ]


async def get_candidates_for_tenant(
    session: AsyncSession,
    tenant_id: str,
    exclude_submission_id: str | None = None,
    *,
    query_hashes: set[int] | None = None,
    max_candidates: int = 250,
) -> list[CorpusCandidate]:
    """Return global + tenant corpus docs, pre-filtering large corpora via Winnowing."""
    await apply_rls_tenant_context(session, tenant_id)
    base_filters = [
        or_(
            CorpusDocument.tenant_id.is_(None),
            CorpusDocument.tenant_id == tenant_id,
        )
    ]
    if exclude_submission_id:
        base_filters.append(
            or_(
                CorpusDocument.source_submission_id.is_(None),
                CorpusDocument.source_submission_id != exclude_submission_id,
            )
        )

    # For large tenant repositories, pre-filter using corpus_chunks GIN/Winnowing index
    # before hydrating full_text blobs into memory.
    selected_ids: list[str] | None = None
    if query_hashes:
        count_stmt = select(func.count(CorpusDocument.id)).where(*base_filters)
        count_res = await session.execute(count_stmt)
        raw_cnt = count_res.scalar_one() if hasattr(count_res, "scalar_one") else 0
        total_rows = int(raw_cnt or 0)
        if total_rows > 60:
            chunk_hits = await query_candidates_via_chunks(
                session,
                tenant_id=tenant_id,
                query_hashes=query_hashes,
                exclude_submission_id=exclude_submission_id,
                top_k=max_candidates,
            )
            if chunk_hits:
                return chunk_hits
            fp_stmt = (
                select(CorpusDocument.id, CorpusDocument.winnowing_hashes_json)
                .where(*base_filters)
                .order_by(desc(CorpusDocument.created_at), desc(CorpusDocument.id))
                .limit(1000)
            )
            scored: list[tuple[int, str]] = []
            for doc_id, raw_hashes in (await session.execute(fp_stmt)).all():
                try:
                    doc_hashes = json.loads(raw_hashes or "[]")
                    overlap = sum(
                        1 for h in doc_hashes if isinstance(h, int) and h in query_hashes
                    )
                except (ValueError, TypeError):
                    overlap = 0
                if overlap > 0:
                    scored.append((overlap, str(doc_id)))
            scored.sort(key=lambda x: x[0], reverse=True)
            selected_ids = [doc_id for _, doc_id in scored[:max_candidates]]
            if not selected_ids:
                return []

    stmt = (
        select(CorpusDocument)
        .options(defer(CorpusDocument.winnowing_hashes_json))
        .where(*base_filters)
    )
    if selected_ids is not None:
        stmt = stmt.where(CorpusDocument.id.in_(selected_ids))
    else:
        stmt = stmt.order_by(
            desc(CorpusDocument.created_at), desc(CorpusDocument.id)
        ).limit(max_candidates)
    rows = (await session.execute(stmt)).scalars().all()
    return [
        CorpusCandidate(
            corpus_id=row.id,
            title=row.title,
            domain=row.domain,
            source_category=row.source_category,  # type: ignore[arg-type]
            source_url=row.source_url,
            full_text=row.full_text,
        )
        for row in rows
    ]


async def list_corpus_documents_for_tenant(
    session: AsyncSession,
    tenant_id: str,
    limit: int = 100,
) -> list[CorpusDocument]:
    """List global + tenant-owned corpus entries visible to the institution."""
    await apply_rls_tenant_context(session, tenant_id)
    stmt = (
        select(CorpusDocument)
        .options(defer(CorpusDocument.winnowing_hashes_json))
        .where(
            or_(
                CorpusDocument.tenant_id.is_(None),
                CorpusDocument.tenant_id == tenant_id,
            )
        )
        .order_by(desc(CorpusDocument.created_at), desc(CorpusDocument.id))
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_corpus_summaries_for_tenant(
    session: AsyncSession,
    tenant_id: str,
    limit: int = 120,
) -> list[tuple[CorpusDocument, int]]:
    """List corpus metadata + SQL-computed word count without loading full_text blobs."""
    await apply_rls_tenant_context(session, tenant_id)
    trimmed = func.trim(CorpusDocument.full_text)
    word_count_expr = case(
        (func.length(trimmed) == 0, 0),
        else_=(
            func.length(trimmed)
            - func.length(func.replace(trimmed, " ", ""))
            + 1
        ),
    )
    stmt = (
        select(CorpusDocument, word_count_expr)
        .options(
            defer(CorpusDocument.full_text),
            defer(CorpusDocument.winnowing_hashes_json),
        )
        .where(
            or_(
                CorpusDocument.tenant_id.is_(None),
                CorpusDocument.tenant_id == tenant_id,
            )
        )
        .order_by(desc(CorpusDocument.created_at), desc(CorpusDocument.id))
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return [(row[0], int(row[1] or 0)) for row in rows]


async def delete_tenant_corpus_document(
    session: AsyncSession,
    tenant_id: str,
    corpus_id: str,
) -> bool:
    """Delete ONLY a corpus document owned by this tenant (never global rows)."""
    await apply_rls_tenant_context(session, tenant_id)
    stmt = select(CorpusDocument).where(
        CorpusDocument.id == corpus_id,
        CorpusDocument.tenant_id == tenant_id,
    )
    row = (await session.execute(stmt)).scalars().first()
    if row is None:
        return False
    await session.delete(row)
    await session.commit()
    return True


async def index_corpus_document(
    session: AsyncSession,
    *,
    tenant_id: str | None,
    source_category: SourceCategory,
    title: str,
    domain: str,
    full_text: str,
    source_url: str | None = None,
    external_id: str | None = None,
    source_submission_id: str | None = None,
    explicit_id: str | None = None,
    license_class: LicenseClass = "FAIR_USE_EXCERPT",
    language_code: str = "id",
) -> CorpusDocument:
    """Idempotently store a corpus document with chunked Winnowing fingerprints."""
    await apply_rls_tenant_context(session, tenant_id)
    sha = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
    existing_stmt = select(CorpusDocument).where(
        CorpusDocument.content_sha256 == sha,
        CorpusDocument.source_category == source_category,
    )
    if tenant_id is None:
        existing_stmt = existing_stmt.where(CorpusDocument.tenant_id.is_(None))
    else:
        existing_stmt = existing_stmt.where(
            CorpusDocument.tenant_id == tenant_id
        )

    existing = (await session.execute(existing_stmt)).scalars().first()
    if existing is not None:
        return existing

    winnowing_json, chunk_specs = await asyncio.to_thread(
        lambda: (
            _compute_winnowing_json_sync(full_text),
            chunk_text_for_corpus(
                full_text,
                license_class=license_class,
                language_code=language_code,
            ),
        )
    )

    row = CorpusDocument(
        id=explicit_id or str(uuid.uuid4()),
        tenant_id=tenant_id,
        source_submission_id=source_submission_id,
        source_category=source_category,
        external_id=external_id,
        title=title,
        domain=domain,
        source_url=source_url,
        content_sha256=sha,
        full_text=full_text,
        winnowing_hashes_json=winnowing_json,
    )
    session.add(row)
    await session.flush()

    bind = session.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    for spec in chunk_specs:
        c_row = CorpusChunkRow(
            corpus_doc_id=row.id,
            tenant_id=tenant_id,
            chunk_index=spec.chunk_index,
            language_code=spec.language_code,
            license_class=spec.license_class,
            chunk_text=spec.chunk_text,
            stemmed_text=spec.stemmed_text,
            winnowing_hashes_json=json.dumps(list(spec.winnowing_hashes)),
        )
        session.add(c_row)
        await session.flush()
        if dialect_name == "postgresql" and spec.winnowing_hashes:
            await session.execute(
                text(
                    "UPDATE corpus_chunks SET winnowing_hashes = CAST(:h AS BIGINT[]) "
                    "WHERE id = :cid"
                ),
                {"h": list(spec.winnowing_hashes), "cid": c_row.id},
            )
    return row
