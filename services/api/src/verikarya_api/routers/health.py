"""Liveness (/v1/health) and DB-backed readiness (/v1/ready) probe endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..infrastructure.database import get_db

router = APIRouter(prefix="/v1", tags=["Health"])

_READY_CACHE_TTL_S = 5.0


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Lightweight liveness probe without leaking runtime environment details."""
    return {"status": "ok", "service": "verikarya-api"}


@router.get("/ready")
async def readiness_check(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Verify database connectivity (per-app 5s cache to protect connection pool)."""
    now = time.monotonic()
    last_ok = float(getattr(request.app.state, "last_ready_ok_monotonic", 0.0))
    if last_ok > 0.0 and (now - last_ok) < _READY_CACHE_TTL_S:
        return {"status": "ready", "database": "ok"}

    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Basis data tidak tersedia.",
        ) from exc

    request.app.state.last_ready_ok_monotonic = now
    return {"status": "ready", "database": "ok"}
