"""Submissions router: upload (PDF/DOCX/TXT/MD), collusion, SSE & UU PDP delete."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from similarity_core import (
    MAX_FILE_BYTES,
    DocumentParseError,
    ForensicFlag,
    PeerSubmissionDoc,
    compute_peer_collusion_pairs,
    parse_document_bytes,
)
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.security import (
    AuthenticatedUser,
    build_content_disposition,
    get_current_user,
    require_reviewer_role,
    sanitize_download_filename,
)
from ..infrastructure.database import get_db
from ..infrastructure.models import CorpusDocument
from ..infrastructure.storage import SubmissionFileStore
from ..repositories.submission_repo import (
    get_citation_issue_counts,
    get_report_for_user,
    get_submission_for_user,
    get_tenant_by_id,
    list_submissions_for_user,
    list_tenant_submissions_for_collusion,
)
from ..schemas.api_schemas import (
    FullReportResponse,
    PeerCollusionPairDTO,
    ScanJobAcceptedResponse,
    SubmissionListItem,
    TextSubmissionRequest,
)
from ..services.job_queue import (
    VALID_ENGINE_MODES,
    JobQueueOverloadedError,
    ScanJobRegistry,
    ScanJobState,
)
from ..services.report_service import serialize_full_report
from ..services.scan_service import execute_full_scan

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/submissions", tags=["Submissions"])


def _get_file_store(request: Request) -> SubmissionFileStore:
    store: SubmissionFileStore = request.app.state.file_store
    return store


def _get_scan_jobs(request: Request) -> ScanJobRegistry:
    registry: ScanJobRegistry = request.app.state.scan_jobs
    return registry


def _get_session_maker(request: Request) -> async_sessionmaker[AsyncSession]:
    maker: async_sessionmaker[AsyncSession] = request.app.state.session_maker
    return maker


async def _enqueue_scan_job(
    request: Request,
    session: AsyncSession,
    current_user: AuthenticatedUser,
    *,
    title: str,
    author_name: str,
    faculty: str,
    original_filename: str,
    mime_type: str,
    raw_bytes: bytes,
    extracted_text: str,
    page_count: int,
    deposit_policy: str,
    pdf_forensic_flags: tuple[ForensicFlag, ...] = (),
    idempotency_key: str | None = None,
    batch_id: str | None = None,
    engine_mode: str = "verikarya_sovereign_v6",
    initial_filters: dict[str, object] | None = None,
) -> ScanJobAcceptedResponse:
    registry = _get_scan_jobs(request)
    file_store = _get_file_store(request)
    session_maker = _get_session_maker(request)
    safe_engine = (
        engine_mode
        if engine_mode in VALID_ENGINE_MODES
        else "verikarya_sovereign_v6"
    )

    if idempotency_key:
        existing_db = await registry.find_existing_idempotent_job(
            session, current_user, idempotency_key
        )
        if existing_db is not None:
            return ScanJobAcceptedResponse(
                job_id=existing_db.id,
                status=existing_db.status,
                events_url=f"/v1/submissions/jobs/{existing_db.id}/events",
            )

    new_job_id = str(uuid.uuid4())
    db_job, created_new = await registry.persist_new_db_job(
        session,
        current_user,
        job_id=new_job_id,
        idempotency_key=idempotency_key,
        batch_id=batch_id,
        engine_mode=safe_engine,
        initial_filters=initial_filters,
    )
    if not created_new:
        return ScanJobAcceptedResponse(
            job_id=db_job.id,
            status=db_job.status,
            events_url=f"/v1/submissions/jobs/{db_job.id}/events",
        )

    async def _runner(job: ScanJobState) -> None:
        try:
            async with session_maker() as bg_session:

                async def _on_stage(
                    stage_idx: int, stage: str, label: str, progress_pct: int
                ) -> None:
                    registry.emit_stage(
                        job,
                        stage_idx=stage_idx,
                        stage=stage,
                        label=label,
                        progress_pct=progress_pct,
                    )
                    await registry.update_db_job_state(
                        session_maker,
                        job.job_id,
                        current_user.tenant_id,
                        status="RUNNING",
                        stage_idx=stage_idx,
                        progress_pct=progress_pct,
                    )

                sub, rep = await execute_full_scan(
                    bg_session,
                    file_store,
                    current_user,
                    title=title,
                    author_name=author_name,
                    faculty=faculty,
                    original_filename=original_filename,
                    mime_type=mime_type,
                    raw_bytes=raw_bytes,
                    extracted_text=extracted_text,
                    page_count=page_count,
                    deposit_policy=deposit_policy,
                    pdf_forensic_flags=pdf_forensic_flags,
                    initial_filters=initial_filters,
                    on_stage=_on_stage,
                )
                await registry.update_db_job_state(
                    session_maker,
                    job.job_id,
                    current_user.tenant_id,
                    status="COMPLETED",
                    stage_idx=3,
                    progress_pct=100,
                    submission_id=sub.id,
                    report_id=rep.id,
                    completed=True,
                )
                registry.mark_complete(
                    job,
                    submission_id=sub.id,
                    report_id=rep.id,
                    similarity_index_pct=rep.similarity_index_pct,
                    word_count=sub.word_count,
                )
        except Exception as exc:
            logger.exception("Async scan job %s failed: %s", job.job_id, exc)
            err_msg = (
                "Pemindaian naskah gagal diproses oleh server. Silakan coba ulang."
            )
            await registry.update_db_job_state(
                session_maker,
                job.job_id,
                current_user.tenant_id,
                status="FAILED",
                error_code="SCAN_EXECUTION_ERROR",
                error_detail=err_msg,
                completed=True,
            )
            registry.mark_failed(job, err_msg)

    try:
        job = registry.start_background_job(
            current_user,
            _runner,
            job_id=db_job.id,
            engine_mode=safe_engine,
            batch_id=batch_id,
        )
    except JobQueueOverloadedError as exc:
        await registry.update_db_job_state(
            session_maker,
            db_job.id,
            current_user.tenant_id,
            status="FAILED",
            error_code="QUEUE_OVERLOADED",
            error_detail=str(exc),
            completed=True,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
            headers={"Retry-After": "5"},
        ) from exc
    return ScanJobAcceptedResponse(
        job_id=job.job_id,
        status=job.status,
        events_url=f"/v1/submissions/jobs/{job.job_id}/events",
    )


@router.get("", response_model=list[SubmissionListItem])
async def list_submissions(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[SubmissionListItem]:
    rows = await list_submissions_for_user(session, current_user)
    sub_ids = [sub.id for sub in rows if sub.report is not None]
    cite_counts = await get_citation_issue_counts(
        session, sub_ids, current_user.tenant_id
    )
    items: list[SubmissionListItem] = []
    for sub in rows:
        if sub.report is None:
            continue
        flags = json.loads(sub.forensic_flags_json or "[]")
        items.append(
            SubmissionListItem(
                submission_id=sub.id,
                report_id=sub.report.id,
                numeric_submission_id=sub.numeric_submission_id,
                filename=sub.original_filename,
                title=sub.title,
                author_name=sub.author_name,
                faculty=sub.faculty,
                deposit_policy=sub.deposit_policy,
                word_count=sub.word_count,
                char_count=sub.char_count,
                page_count=sub.page_count,
                similarity_index_pct=sub.report.similarity_index_pct,
                ai_display_label=str(
                    getattr(sub.report, "ai_display_label", "N/A") or "N/A"
                ),
                forensic_flag_count=len(flags),
                citation_issue_count=cite_counts.get(sub.id, 0),
                created_at=sub.created_at,
            )
        )
    return items


@router.get("/collusion", response_model=list[PeerCollusionPairDTO])
async def get_peer_collusion_matrix(
    min_similarity_pct: int = Query(default=15, ge=5, le=95),
    current_user: AuthenticatedUser = Depends(require_reviewer_role),
    session: AsyncSession = Depends(get_db),
) -> list[PeerCollusionPairDTO]:
    """Detect intra-cohort peer collusion across tenant submissions (body only)."""
    subs = await list_tenant_submissions_for_collusion(
        session, current_user.tenant_id, limit=80
    )
    peer_docs = [
        PeerSubmissionDoc(
            submission_id=s.id,
            title=s.title,
            author_name=s.author_name,
            raw_text=s.extracted_text,
            user_id=s.user_id,
        )
        for s in subs
        if len(s.extracted_text) >= 120
    ]
    pairs = await asyncio.to_thread(
        compute_peer_collusion_pairs,
        peer_docs,
        min_similarity_pct=min_similarity_pct,
    )
    return [
        PeerCollusionPairDTO(
            submission_a_id=p.submission_a_id,
            submission_a_title=p.submission_a_title,
            submission_a_author=p.submission_a_author,
            submission_b_id=p.submission_b_id,
            submission_b_title=p.submission_b_title,
            submission_b_author=p.submission_b_author,
            shared_fingerprints=p.shared_fingerprints,
            similarity_pct=p.similarity_pct,
            body_overlap_pct=p.body_overlap_pct,
            matched_word_count=p.matched_word_count,
            sample_shared_phrase=p.sample_shared_phrase,
        )
        for p in pairs
    ]


@router.post(
    "", response_model=FullReportResponse, status_code=status.HTTP_201_CREATED
)
async def upload_document_submission(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default="", max_length=300),
    author_name: str = Form(default="", max_length=200),
    faculty: str = Form(default="Fakultas Ilmu Komputer", max_length=200),
    deposit_policy: str = Form(default="NO_REPOSITORY"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    if deposit_policy not in ("NO_REPOSITORY", "INSTITUTION_ONLY"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Kebijakan repositori harus NO_REPOSITORY atau INSTITUTION_ONLY."
            ),
        )

    safe_filename = sanitize_download_filename(
        file.filename or "naskah.pdf", fallback="naskah.pdf"
    )
    raw_bytes = await file.read(MAX_FILE_BYTES + 1)
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Ukuran berkas melampaui batas maksimum 100 MB.",
        )

    try:
        parsed = await asyncio.to_thread(
            parse_document_bytes, safe_filename, raw_bytes
        )
    except DocumentParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    doc_title = (
        title.strip()
        or Path(safe_filename).stem.replace("_", " ").replace("-", " ")
    )
    safe_author = (author_name.strip() or current_user.full_name)[:200]
    file_store = _get_file_store(request)

    _, report = await execute_full_scan(
        session,
        file_store,
        current_user,
        title=doc_title[:300],
        author_name=safe_author,
        faculty=faculty.strip()[:200],
        original_filename=safe_filename,
        mime_type=parsed.mime_type,
        raw_bytes=raw_bytes,
        extracted_text=parsed.text,
        page_count=parsed.page_count,
        deposit_policy=deposit_policy,
        pdf_forensic_flags=parsed.pdf_forensic_flags,
    )

    loaded = await get_report_for_user(session, report.id, current_user)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gagal memuat laporan.",
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    return serialize_full_report(loaded, tenant=tenant)


@router.post(
    "/text",
    response_model=FullReportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_text_scan(
    request: Request,
    payload: TextSubmissionRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> FullReportResponse:
    cleaned = (
        payload.text_content.replace("\r\n", "\n").replace("\r", "\n").strip()
    )
    if len(cleaned.split()) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Teks naskah minimal terdiri dari 10 kata untuk dipindai.",
        )

    safe_filename = sanitize_download_filename(
        payload.filename, fallback="naskah.txt"
    )
    raw_bytes = cleaned.encode("utf-8")
    est_pages = max(1, (len(cleaned.split()) + 349) // 350)
    file_store = _get_file_store(request)

    _, report = await execute_full_scan(
        session,
        file_store,
        current_user,
        title=payload.title,
        author_name=payload.author_name or current_user.full_name,
        faculty=payload.faculty,
        original_filename=safe_filename,
        mime_type="text/plain",
        raw_bytes=raw_bytes,
        extracted_text=cleaned,
        page_count=est_pages,
        deposit_policy=payload.deposit_policy,
    )

    loaded = await get_report_for_user(session, report.id, current_user)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gagal memuat laporan.",
        )
    tenant = await get_tenant_by_id(session, current_user.tenant_id)
    return serialize_full_report(loaded, tenant=tenant)


@router.post(
    "/async",
    response_model=ScanJobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document_submission_async(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default="", max_length=300),
    author_name: str = Form(default="", max_length=200),
    faculty: str = Form(default="Fakultas Ilmu Komputer", max_length=200),
    deposit_policy: str = Form(default="NO_REPOSITORY"),
    engine_mode: str = Form(default="verikarya_sovereign_v6"),
    batch_id: str | None = Form(default=None, max_length=36),
    exclude_quotes: bool = Form(default=False),
    exclude_bibliography: bool = Form(default=False),
    exclude_citations: bool = Form(default=False),
    exclude_abstract: bool = Form(default=False),
    exclude_small_match_words: int = Form(default=0, ge=0, le=100),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ScanJobAcceptedResponse:
    """Enqueue file scan asynchronously with durable DB tracking & live SSE progress."""
    if deposit_policy not in ("NO_REPOSITORY", "INSTITUTION_ONLY"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Kebijakan repositori harus NO_REPOSITORY atau INSTITUTION_ONLY."
            ),
        )

    safe_filename = sanitize_download_filename(
        file.filename or "naskah.pdf", fallback="naskah.pdf"
    )
    raw_bytes = await file.read(MAX_FILE_BYTES + 1)
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Ukuran berkas melampaui batas maksimum 100 MB.",
        )

    try:
        parsed = await asyncio.to_thread(
            parse_document_bytes, safe_filename, raw_bytes
        )
    except DocumentParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    doc_title = (
        title.strip()
        or Path(safe_filename).stem.replace("_", " ").replace("-", " ")
    )
    safe_author = (author_name.strip() or current_user.full_name)[:200]
    initial_filters: dict[str, object] = {
        "exclude_quotes": exclude_quotes,
        "exclude_bibliography": exclude_bibliography,
        "exclude_citations": exclude_citations,
        "exclude_abstract": exclude_abstract,
        "exclude_small_match_words": exclude_small_match_words,
    }
    return await _enqueue_scan_job(
        request,
        session,
        current_user,
        title=doc_title[:300],
        author_name=safe_author,
        faculty=faculty.strip()[:200],
        original_filename=safe_filename,
        mime_type=parsed.mime_type,
        raw_bytes=raw_bytes,
        extracted_text=parsed.text,
        page_count=parsed.page_count,
        deposit_policy=deposit_policy,
        pdf_forensic_flags=parsed.pdf_forensic_flags,
        idempotency_key=idempotency_key,
        batch_id=batch_id,
        engine_mode=engine_mode,
        initial_filters=initial_filters,
    )


@router.post(
    "/text/async",
    response_model=ScanJobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_text_scan_async(
    request: Request,
    payload: TextSubmissionRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ScanJobAcceptedResponse:
    """Enqueue text scan asynchronously with durable DB tracking & live SSE progress."""
    cleaned = (
        payload.text_content.replace("\r\n", "\n").replace("\r", "\n").strip()
    )
    if len(cleaned.split()) < 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Teks naskah minimal terdiri dari 10 kata untuk dipindai.",
        )

    safe_filename = sanitize_download_filename(
        payload.filename, fallback="naskah.txt"
    )
    raw_bytes = cleaned.encode("utf-8")
    est_pages = max(1, (len(cleaned.split()) + 349) // 350)
    return await _enqueue_scan_job(
        request,
        session,
        current_user,
        title=payload.title,
        author_name=payload.author_name or current_user.full_name,
        faculty=payload.faculty,
        original_filename=safe_filename,
        mime_type="text/plain",
        raw_bytes=raw_bytes,
        extracted_text=cleaned,
        page_count=est_pages,
        deposit_policy=payload.deposit_policy,
        idempotency_key=idempotency_key,
    )


@router.get("/jobs/{job_id}/events")
async def stream_scan_job_events(
    request: Request,
    job_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream real-time 4-stage SSE scan transitions from memory, Redis PubSub, or DB."""
    registry = _get_scan_jobs(request)
    job = registry.get_job_for_user(job_id, current_user)
    if job is not None:
        stream = registry.stream_events(job)
    else:
        db_job = await registry.get_db_job_for_user(session, job_id, current_user)
        if db_job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pekerjaan pemindaian tidak ditemukan.",
            )
        stream = registry.stream_db_or_pubsub_events(db_job)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{submission_id}/events")
async def stream_submission_events(
    submission_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Server-Sent Events (SSE) 4-stage pipeline + final status stream."""
    sub = await get_submission_for_user(session, submission_id, current_user)
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Naskah tidak ditemukan.",
        )

    stages = [
        {
            "stage": "STAGE_0_FORENSICS",
            "label": "Forensik Anti-Evasi & Zonasi",
            "progress_pct": 25,
            "done": True,
        },
        {
            "stage": "STAGE_1_RETRIEVAL",
            "label": "Pencarian 3 Korpus (Publikasi, Web, Institusi)",
            "progress_pct": 55,
            "done": True,
        },
        {
            "stage": "STAGE_2_ALIGNMENT",
            "label": "Penyelarasan Seed-and-Extend L0-L2",
            "progress_pct": 80,
            "done": True,
        },
        {
            "stage": "STAGE_3_SCORING",
            "label": "Interval-Union & Audit Sitasi DOI",
            "progress_pct": 100,
            "done": True,
        },
    ]
    payload = {
        "submission_id": sub.id,
        "report_id": sub.report.id if sub.report else None,
        "status": sub.status,
        "similarity_index_pct": (
            sub.report.similarity_index_pct if sub.report else 0
        ),
        "word_count": sub.word_count,
    }

    async def _event_generator() -> AsyncIterator[str]:
        for st in stages:
            yield f"event: stage\ndata: {json.dumps(st)}\n\n"
        yield f"event: status\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{submission_id}/download")
async def download_original_submission(
    request: Request,
    submission_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Turnitin Download Menu Option 3: Originally Submitted File."""
    sub = await get_submission_for_user(session, submission_id, current_user)
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Naskah tidak ditemukan.",
        )

    file_store = _get_file_store(request)
    content = await asyncio.to_thread(file_store.read, sub.storage_object_key)
    if content is None:
        content = sub.extracted_text.encode("utf-8")

    return Response(
        content=content,
        media_type=sub.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": build_content_disposition(
                sub.original_filename
            ),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/{submission_id}", status_code=status.HTTP_200_OK)
async def delete_submission_permanently(
    request: Request,
    submission_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """UU PDP Pasal 8 Right to Erasure: permanently removes file & report."""
    sub = await get_submission_for_user(session, submission_id, current_user)
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Naskah tidak ditemukan.",
        )

    storage_key = sub.storage_object_key
    await session.execute(
        delete(CorpusDocument).where(
            CorpusDocument.source_submission_id == sub.id
        )
    )
    await session.delete(sub)
    await session.commit()
    await asyncio.to_thread(_get_file_store(request).delete, storage_key)

    return {"status": "deleted", "submission_id": submission_id}
