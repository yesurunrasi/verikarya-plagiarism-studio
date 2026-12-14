"""Institutional reference corpus management router (strict tenant isolation)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import (
    AuthenticatedUser,
    get_current_user,
    require_reviewer_role,
)
from ..infrastructure.database import get_db
from ..infrastructure.models import CorpusDocument
from ..repositories.corpus_repo import (
    delete_tenant_corpus_document,
    index_corpus_document,
    list_corpus_summaries_for_tenant,
)
from ..schemas.api_schemas import (
    CorpusDocumentCreateRequest,
    CorpusDocumentDTO,
)

router = APIRouter(prefix="/v1/corpus", tags=["Corpus"])


def _to_dto(row: CorpusDocument, *, word_count: int | None = None) -> CorpusDocumentDTO:
    wc = word_count if word_count is not None else len(row.full_text.split())
    return CorpusDocumentDTO(
        corpus_id=row.id,
        title=row.title,
        domain=row.domain,
        source_category=row.source_category,
        source_url=row.source_url,
        word_count=wc,
        is_global=row.tenant_id is None,
        source_submission_id=row.source_submission_id,
        created_at=row.created_at,
    )


@router.get("", response_model=list[CorpusDocumentDTO])
async def list_corpus_documents(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[CorpusDocumentDTO]:
    """List global + tenant-scoped reference corpus documents without blob reads."""
    rows = await list_corpus_summaries_for_tenant(
        session, current_user.tenant_id, limit=120
    )
    return [_to_dto(row, word_count=wc) for row, wc in rows]


@router.post(
    "", response_model=CorpusDocumentDTO, status_code=status.HTTP_201_CREATED
)
async def create_corpus_document(
    payload: CorpusDocumentCreateRequest,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> CorpusDocumentDTO:
    """Index a new tenant-scoped institutional reference document."""
    row = await index_corpus_document(
        session,
        tenant_id=current_user.tenant_id,
        source_category=payload.source_category,
        title=payload.title.strip(),
        domain=payload.domain.strip(),
        source_url=(payload.source_url.strip() if payload.source_url else None),
        full_text=payload.full_text.strip(),
    )
    await session.commit()
    return _to_dto(row)


@router.delete("/{corpus_id}", status_code=status.HTTP_200_OK)
async def delete_corpus_document(
    corpus_id: str,
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a tenant-owned corpus entry (global & other-tenant rows return 404)."""
    deleted = await delete_tenant_corpus_document(
        session, current_user.tenant_id, corpus_id
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Dokumen korpus institusi tidak ditemukan atau bersifat global."
            ),
        )
    return {"status": "deleted", "corpus_id": corpus_id}
