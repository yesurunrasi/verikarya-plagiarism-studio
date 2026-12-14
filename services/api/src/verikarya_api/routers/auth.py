"""Authentication & Session routes (offloaded PBKDF2, anti-enumeration, strict student-only self-registration)."""

from __future__ import annotations

import asyncio
import hashlib
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.security import (
    DUMMY_PASSWORD_HASH,
    AuthenticatedUser,
    create_access_token,
    get_current_user,
    hash_password,
    revoke_jti,
    verify_better_auth_bridge_token_async,
    verify_password,
)
from ..infrastructure.database import (
    apply_rls_auth_lookup_context,
    apply_rls_tenant_context,
    get_db,
)
from ..infrastructure.models import Tenant, User
from ..schemas.api_schemas import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    UserProfileResponse,
)

router = APIRouter(prefix="/v1/auth", tags=["Auth"])


def _build_auth_response(user: User, tenant_name: str) -> AuthTokenResponse:
    auth_user = AuthenticatedUser(
        user_id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
    )
    return AuthTokenResponse(
        access_token=create_access_token(auth_user),
        user=UserProfileResponse(
            user_id=user.id,
            tenant_id=user.tenant_id,
            tenant_name=tenant_name,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
        ),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Public self-registration assigns 'student' role (disabled in prod; use Better Auth)."""
    if settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pendaftaran akun baru pada lingkungan produksi wajib melalui Better Auth.",
        )
    cleaned_slug = payload.tenant_slug.strip().lower()
    if cleaned_slug.startswith("user-"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace pribadi Better Auth tidak dapat digabungi melalui pendaftaran institusi.",
        )
    tenant = (
        await session.execute(select(Tenant).where(Tenant.slug == cleaned_slug))
    ).scalars().first()
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Institusi (tenant) tidak ditemukan.",
        )

    normalized_email = payload.email.strip().lower()
    await apply_rls_auth_lookup_context(session, email=normalized_email)
    existing = (
        await session.execute(select(User).where(User.email == normalized_email))
    ).scalars().first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Alamat email sudah terdaftar.",
        )

    await apply_rls_tenant_context(session, tenant.id)
    pw_hash = await asyncio.to_thread(hash_password, payload.password)
    user = User(
        id=str(uuid.uuid4()),
        tenant_id=tenant.id,
        email=normalized_email,
        full_name=payload.full_name.strip(),
        role="student",
        password_hash=pw_hash,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Alamat email sudah terdaftar.",
        ) from exc

    return _build_auth_response(user, tenant.name)


@router.post("/login", response_model=AuthTokenResponse)
async def login_user(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    normalized_email = payload.email.strip().lower()
    await apply_rls_auth_lookup_context(session, email=normalized_email)
    user = (
        await session.execute(select(User).where(User.email == normalized_email))
    ).scalars().first()

    # Equalize timing across known, Better-Auth-managed, and unknown accounts
    local_hash = (
        user.password_hash
        if user is not None and user.password_hash.startswith("pbkdf2_sha256$")
        else None
    )
    target_hash = local_hash if local_hash is not None else DUMMY_PASSWORD_HASH
    password_ok = await asyncio.to_thread(verify_password, payload.password, target_hash)
    if user is None or local_hash is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau kata sandi tidak cocok.",
        )

    tenant = (await session.execute(select(Tenant).where(Tenant.id == user.tenant_id))).scalars().first()
    return _build_auth_response(user, tenant.name if tenant else "Institusi Akademik")


@router.post("/better-auth/exchange", response_model=AuthTokenResponse)
async def exchange_better_auth_session(
    x_better_auth_bridge: str | None = Header(
        default=None, alias="X-Better-Auth-Bridge"
    ),
    session: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Exchange a single-use Better Auth server bridge JWT for an isolated workspace JWT."""
    claims = await verify_better_auth_bridge_token_async(x_better_auth_bridge or "")
    await apply_rls_auth_lookup_context(
        session,
        email=claims.email,
        external_auth_id=claims.external_auth_id,
    )

    user = (
        await session.execute(
            select(User).where(User.external_auth_id == claims.external_auth_id)
        )
    ).scalars().first()

    if user is not None:
        await apply_rls_tenant_context(session, user.tenant_id)
        if claims.full_name and user.full_name != claims.full_name:
            user.full_name = claims.full_name
            await session.commit()
        tenant = (
            await session.execute(select(Tenant).where(Tenant.id == user.tenant_id))
        ).scalars().first()
        return _build_auth_response(
            user, tenant.name if tenant else f"Workspace {user.full_name}"
        )

    # Anti-account-takeover: never hijack an existing local/institutional account by email
    email_collision = (
        await session.execute(select(User).where(User.email == claims.email))
    ).scalars().first()
    if email_collision is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Alamat email sudah terhubung dengan akun institusi lokal lain. "
                "Gunakan alamat email berbeda untuk akun Better Auth."
            ),
        )

    # Provision a strictly isolated personal tenant so user data & API keys never leak
    slug_digest = hashlib.sha256(claims.external_auth_id.encode("utf-8")).hexdigest()[:12]
    new_tenant_id = str(uuid.uuid4())
    tenant_name = f"Workspace {claims.full_name[:60]}"
    new_tenant = Tenant(
        id=new_tenant_id,
        slug=f"user-{slug_digest}",
        name=tenant_name,
        default_similarity_threshold=20.0,
    )
    new_user = User(
        id=str(uuid.uuid4()),
        tenant_id=new_tenant_id,
        email=claims.email,
        full_name=claims.full_name,
        role="owner",
        auth_provider="better_auth",
        external_auth_id=claims.external_auth_id,
        password_hash=f"!external_better_auth:{uuid.uuid4().hex}",
    )

    await apply_rls_tenant_context(session, new_tenant_id)
    session.add(new_tenant)
    await session.flush()
    session.add(new_user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        await apply_rls_auth_lookup_context(
            session,
            email=claims.email,
            external_auth_id=claims.external_auth_id,
        )
        recovered = (
            await session.execute(
                select(User).where(User.external_auth_id == claims.external_auth_id)
            )
        ).scalars().first()
        if recovered is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Konflik pembuatan workspace pengguna. Silakan coba masuk kembali.",
            ) from exc
        rec_tenant = (
            await session.execute(select(Tenant).where(Tenant.id == recovered.tenant_id))
        ).scalars().first()
        return _build_auth_response(
            recovered, rec_tenant.name if rec_tenant else tenant_name
        )

    return _build_auth_response(new_user, new_tenant.name)


@router.post("/demo-session", response_model=AuthTokenResponse)
async def issue_demo_session(
    role: str = Query(default="instructor", pattern="^(instructor|student)$"),
    session: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Development-only sandbox session issuer (strictly disabled in production)."""
    if settings.is_production or not settings.enable_demo_auth:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sesi demo dinonaktifkan pada konfigurasi keamanan ini.",
        )
    email = "dosen@univ-nusantara.ac.id" if role == "instructor" else "raka@univ-nusantara.ac.id"
    await apply_rls_auth_lookup_context(session, email=email)
    user = (await session.execute(select(User).where(User.email == email))).scalars().first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Akun demo tidak ditemukan.")

    tenant = (await session.execute(select(Tenant).where(Tenant.id == user.tenant_id))).scalars().first()
    return _build_auth_response(user, tenant.name if tenant else "Universitas Nusantara")


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout_user(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str]:
    """Revoke the active session token immediately by JWT ID (jti)."""
    revoke_jti(current_user.jti)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    await apply_rls_tenant_context(session, current_user.tenant_id)
    db_user = (
        await session.execute(
            select(User).where(
                User.id == current_user.user_id,
                User.tenant_id == current_user.tenant_id,
            )
        )
    ).scalars().first()
    if db_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Akun pengguna tidak lagi aktif.",
        )
    tenant = (
        await session.execute(select(Tenant).where(Tenant.id == current_user.tenant_id))
    ).scalars().first()
    return UserProfileResponse(
        user_id=db_user.id,
        tenant_id=db_user.tenant_id,
        tenant_name=tenant.name if tenant else "Institusi Akademik",
        email=db_user.email,
        full_name=db_user.full_name,
        role=db_user.role,
    )
