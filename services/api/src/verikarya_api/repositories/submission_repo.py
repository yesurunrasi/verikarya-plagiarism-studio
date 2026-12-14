"""Tenant-scoped & RBAC-enforced submission/report repository (Anti-IDOR & RLS)."""

from __future__ import annotations

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from ..core.security import AuthenticatedUser
from ..infrastructure.database import (
    apply_rls_public_receipt_context,
    apply_rls_tenant_context,
)
from ..infrastructure.models import (
    CitationAuditRow,
    SimilarityReport,
    Submission,
    Tenant,
)


async def get_tenant_by_id(
    session: AsyncSession, tenant_id: str
) -> Tenant | None:
    """Fetch institutional tenant policy settings by tenant ID."""
    stmt = select(Tenant).where(Tenant.id == tenant_id)
    return (await session.execute(stmt)).scalars().first()


async def list_submissions_for_user(
    session: AsyncSession, user: AuthenticatedUser, limit: int = 50
) -> list[Submission]:
    """List submissions scoped strictly to tenant and role with deferred blobs."""
    await apply_rls_tenant_context(session, user.tenant_id)
    stmt = (
        select(Submission)
        .options(
            defer(Submission.extracted_text),
            defer(Submission.sections_json),
            selectinload(Submission.report).defer(
                SimilarityReport.ai_analysis_json
            ),
        )
        .where(Submission.tenant_id == user.tenant_id)
    )
    if user.role == "student":
        stmt = stmt.where(Submission.user_id == user.user_id)
    stmt = stmt.order_by(
        desc(Submission.created_at), desc(Submission.id)
    ).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def get_citation_issue_counts(
    session: AsyncSession,
    submission_ids: list[str],
    tenant_id: str,
) -> dict[str, int]:
    """Aggregate non-verified citation counts in 1 SQL GROUP BY query (no N+1 blobs)."""
    if not submission_ids:
        return {}
    await apply_rls_tenant_context(session, tenant_id)
    stmt = (
        select(
            CitationAuditRow.submission_id,
            func.count(CitationAuditRow.id),
        )
        .where(
            CitationAuditRow.submission_id.in_(submission_ids),
            CitationAuditRow.status != "verified",
        )
        .group_by(CitationAuditRow.submission_id)
    )
    rows = (await session.execute(stmt)).all()
    return {str(sub_id): int(cnt) for sub_id, cnt in rows}


async def list_tenant_submissions_for_collusion(
    session: AsyncSession, tenant_id: str, limit: int = 100
) -> list[Submission]:
    """Fetch tenant submissions for reviewer-only intra-cohort collusion audit."""
    await apply_rls_tenant_context(session, tenant_id)
    stmt = (
        select(Submission)
        .options(
            defer(Submission.sections_json),
            defer(Submission.forensic_flags_json),
            defer(Submission.citation_consistency_json),
        )
        .where(Submission.tenant_id == tenant_id)
        .order_by(desc(Submission.created_at), desc(Submission.id))
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_submission_for_user(
    session: AsyncSession, submission_id: str, user: AuthenticatedUser
) -> Submission | None:
    """Fetch a single submission only if authorized within tenant & role boundary."""
    await apply_rls_tenant_context(session, user.tenant_id)
    stmt = (
        select(Submission)
        .options(
            selectinload(Submission.report).selectinload(
                SimilarityReport.spans
            ),
            selectinload(Submission.report).selectinload(
                SimilarityReport.audit_logs
            ),
            selectinload(Submission.citations),
        )
        .where(
            Submission.id == submission_id,
            Submission.tenant_id == user.tenant_id,
        )
    )
    if user.role == "student":
        stmt = stmt.where(Submission.user_id == user.user_id)
    return (await session.execute(stmt)).scalars().first()


async def get_report_for_user(
    session: AsyncSession, report_id: str, user: AuthenticatedUser
) -> SimilarityReport | None:
    """Fetch a similarity report strictly enforcing tenant isolation and RBAC."""
    await apply_rls_tenant_context(session, user.tenant_id)
    stmt = (
        select(SimilarityReport)
        .options(
            selectinload(SimilarityReport.submission).selectinload(
                Submission.citations
            ),
            selectinload(SimilarityReport.submission).selectinload(
                Submission.zones
            ),
            selectinload(SimilarityReport.spans),
            selectinload(SimilarityReport.audit_logs),
        )
        .execution_options(populate_existing=True)
        .where(
            SimilarityReport.id == report_id,
            SimilarityReport.tenant_id == user.tenant_id,
        )
    )
    report = (await session.execute(stmt)).scalars().first()
    if report is None:
        return None
    if user.role == "student" and report.submission.user_id != user.user_id:
        return None
    return report


async def get_report_by_receipt_code(
    session: AsyncSession, receipt_code: str
) -> SimilarityReport | None:
    """Public verification lookup strictly by immutable receipt code."""
    await apply_rls_public_receipt_context(session, receipt_code)
    stmt = (
        select(SimilarityReport)
        .options(
            selectinload(SimilarityReport.submission).selectinload(
                Submission.zones
            ),
            selectinload(SimilarityReport.spans),
        )
        .where(SimilarityReport.receipt_code == receipt_code)
    )
    return (await session.execute(stmt)).scalars().first()
