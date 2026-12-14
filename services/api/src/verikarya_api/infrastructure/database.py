"""Async SQLAlchemy 2.0 database engine supporting SQLite and PostgreSQL 17 RLS."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from ..core.config import settings


class Base(DeclarativeBase):
    """Declarative base for all VeriKarya ORM models."""


def _ensure_sqlite_parent(url: str) -> None:
    if url.startswith("sqlite+aiosqlite:///"):
        db_path = Path(url.replace("sqlite+aiosqlite:///", "", 1))
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)


def create_engine_for_url(database_url: str) -> AsyncEngine:
    _ensure_sqlite_parent(database_url)
    engine = create_async_engine(database_url, echo=False, future=True)

    if database_url.startswith("sqlite"):

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(
            dbapi_connection: object, _record: object
        ) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()

    return engine


engine = create_engine_for_url(settings.database_url)
AsyncSessionLocal = async_sessionmaker(
    bind=engine, expire_on_commit=False, class_=AsyncSession
)


async def apply_rls_tenant_context(
    session: AsyncSession, tenant_id: str | None
) -> None:
    """Bind PostgreSQL Row-Level Security tenant variable for the transaction."""
    if not tenant_id:
        return
    bind = session.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    if dialect_name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": tenant_id},
        )


async def apply_rls_public_receipt_context(
    session: AsyncSession, receipt_code: str
) -> None:
    """Bind exact receipt_code for public QR verification under FORCE RLS."""
    if not receipt_code:
        return
    bind = session.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    if dialect_name == "postgresql":
        await session.execute(
            text("SELECT set_config('app.public_receipt_code', :code, true)"),
            {"code": receipt_code},
        )


async def apply_rls_auth_lookup_context(
    session: AsyncSession,
    *,
    email: str | None = None,
    external_auth_id: str | None = None,
    mode: str | None = None,
) -> None:
    """Bind scoped lookup GUC for login/Better Auth/seeding/harvester under PostgreSQL FORCE RLS."""
    bind = session.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    if dialect_name != "postgresql":
        return
    if email:
        await session.execute(
            text("SELECT set_config('app.auth_lookup_email', :em, true)"),
            {"em": email.strip().lower()},
        )
    if external_auth_id:
        await session.execute(
            text("SELECT set_config('app.auth_lookup_external_id', :ext, true)"),
            {"ext": external_auth_id.strip()},
        )
    if mode:
        await session.execute(
            text("SELECT set_config('app.auth_lookup_mode', :md, true)"),
            {"md": mode},
        )


async def apply_rls_webhook_lookup_context(
    session: AsyncSession,
    *,
    lookup_ref: str | None = None,
    tenant_slug: str | None = None,
) -> None:
    """Bind scoped webhook lookup GUCs before querying reports/jobs under FORCE RLS."""
    bind = session.get_bind()
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    if dialect_name != "postgresql":
        return
    if lookup_ref and lookup_ref.strip():
        await session.execute(
            text("SELECT set_config('app.webhook_lookup_ref', :ref, true)"),
            {"ref": lookup_ref.strip()},
        )
    if tenant_slug and tenant_slug.strip():
        await session.execute(
            text("SELECT set_config('app.webhook_tenant_slug', :slug, true)"),
            {"slug": tenant_slug.strip().lower()},
        )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session with clean lifecycle management."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db_schema(target_engine: AsyncEngine | None = None) -> None:
    """Create tables and run versioned reversible migrations on startup."""
    from . import models as _models  # noqa: F401
    from .migrations import (
        ALL_MIGRATIONS,
        apply_migrations,
    )

    eng = target_engine or engine
    async with eng.begin() as conn:
        if conn.dialect.name == "postgresql":
            # Skip DDL cleanly only when ALL migrations (V1..V5) are already applied
            exists = (
                await conn.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                        "WHERE table_schema = 'public' "
                        "AND table_name = 'schema_migrations')"
                    )
                )
            ).scalar_one()
            if exists:
                rows = (
                    await conn.execute(
                        text("SELECT version FROM schema_migrations")
                    )
                ).fetchall()
                applied = {str(r[0]) for r in rows}
                if set(ALL_MIGRATIONS).issubset(applied):
                    return
        await conn.run_sync(Base.metadata.create_all)
        await apply_migrations(conn)
