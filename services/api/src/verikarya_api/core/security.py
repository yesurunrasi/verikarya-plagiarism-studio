"""Authentication (PBKDF2 + PyJWT), RBAC, Redis JWT denylist, strict SSRF guard, and safe headers."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import logging
import re
import secrets
import socket
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlparse

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings

logger = logging.getLogger(__name__)

PBKDF2_ITERATIONS = 600_000
JWT_ISSUER = "verikarya-api"
BETTER_AUTH_BRIDGE_ISSUER = "verikarya-better-auth"
BETTER_AUTH_BRIDGE_AUDIENCE = "verikarya-api"
MAX_BRIDGE_TTL_SECONDS = 300
REVIEWER_ROLES: frozenset[str] = frozenset({"owner", "instructor", "admin"})
_MAX_REVOKED_JTIS = 10_000
_REVOKED_REDIS_PREFIX = "vk:jwt:revoked:"
_bearer_scheme = HTTPBearer(auto_error=False)
_FILENAME_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._\- ]+")
_NUMERIC_OR_HEX_HOST_RE = re.compile(r"^(?:0x[0-9a-f]+|0[0-7]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|0[0-7]+|[0-9]+))*$")
_BLOCKED_IPV6_NETWORKS: tuple[ipaddress.IPv6Network, ...] = (
    ipaddress.IPv6Network("64:ff9b::/96"),  # RFC 6052 Well-Known NAT64 prefix
    ipaddress.IPv6Network("64:ff9b:1::/48"),  # RFC 8215 Local-Use NAT64 prefix
    ipaddress.IPv6Network("::ffff:0:0:0/96"),  # RFC 2765 SIIT IPv4-translated prefix
)
_REVOKED_JTIS: OrderedDict[str, int] = OrderedDict()
_REVOKED_LOCK = threading.Lock()
_REVOKED_REDIS: Any | None = None


def configure_jwt_revocation_redis(redis_client: Any | None) -> None:
    """Attach optional Redis client for cross-replica JWT jti denylist."""
    global _REVOKED_REDIS
    with _REVOKED_LOCK:
        _REVOKED_REDIS = redis_client


def init_jwt_revocation_from_url(redis_url: str) -> None:
    """Connect Redis client for JWT revocation when VERIKARYA_REDIS_URL is set."""
    cleaned = redis_url.strip()
    if not cleaned:
        configure_jwt_revocation_redis(None)
        return
    try:
        import redis as redis_mod

        client = redis_mod.Redis.from_url(
            cleaned,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
            decode_responses=True,
        )
        configure_jwt_revocation_redis(client)
    except Exception as exc:
        logger.warning("Redis JWT denylist unavailable; using local fallback: %s", exc)
        configure_jwt_revocation_redis(None)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified caller identity extracted from signed JWT claims."""

    user_id: str
    tenant_id: str
    email: str
    full_name: str
    role: str
    jti: str = ""


@dataclass(frozen=True)
class BetterAuthBridgeClaims:
    """Verified server-to-server Better Auth session exchange assertion."""

    external_auth_id: str
    email: str
    full_name: str
    email_verified: bool
    jti: str


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and random 16-byte CSPRNG salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


# Precomputed dummy digest used to equalize login latency for unknown emails (anti-enumeration)
DUMMY_PASSWORD_HASH: str = hash_password(secrets.token_urlsafe(32))


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password verification against stored PBKDF2 digest."""
    try:
        algo, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False
    computed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return hmac.compare_digest(computed, expected)


def create_access_token(user: AuthenticatedUser) -> str:
    """Issue a signed HS256 JWT carrying user, tenant, role, iss, and jti claims."""
    now = datetime.now(UTC)
    jti = user.jti or uuid.uuid4().hex
    payload = {
        "sub": user.user_id,
        "tid": user.tenant_id,
        "email": user.email,
        "name": user.full_name,
        "role": user.role,
        "iss": JWT_ISSUER,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _prune_revoked_jtis_locked(now_ts: int) -> None:
    expired = [k for k, exp_ts in _REVOKED_JTIS.items() if exp_ts <= now_ts]
    for k in expired:
        _REVOKED_JTIS.pop(k, None)
    while len(_REVOKED_JTIS) > _MAX_REVOKED_JTIS:
        _REVOKED_JTIS.popitem(last=False)


def revoke_jti(jti: str, exp_ts: int | None = None) -> None:
    """Record a JWT ID as revoked locally and in Redis until natural expiration."""
    cleaned = jti.strip()
    if not cleaned:
        return
    now_ts = int(time.time())
    expiry = exp_ts if exp_ts is not None else now_ts + (settings.jwt_expire_minutes * 60)
    ttl_s = max(60, expiry - now_ts)
    with _REVOKED_LOCK:
        _prune_revoked_jtis_locked(now_ts)
        _REVOKED_JTIS[cleaned] = expiry
        _REVOKED_JTIS.move_to_end(cleaned)
        r_client = _REVOKED_REDIS

    if r_client is not None:
        try:
            r_client.setex(f"{_REVOKED_REDIS_PREFIX}{cleaned}", ttl_s, "1")
        except Exception as exc:
            logger.debug("Redis JWT revoke write skipped: %s", exc)


def is_jti_revoked(jti: str) -> bool:
    """Return True if a JWT ID has been revoked locally or across Redis replicas."""
    if not jti:
        return False
    now_ts = int(time.time())
    with _REVOKED_LOCK:
        exp_ts = _REVOKED_JTIS.get(jti)
        if exp_ts is not None:
            if exp_ts <= now_ts:
                _REVOKED_JTIS.pop(jti, None)
            else:
                return True
        r_client = _REVOKED_REDIS

    if r_client is not None:
        try:
            if bool(r_client.exists(f"{_REVOKED_REDIS_PREFIX}{jti}")):
                return True
        except Exception as exc:
            logger.debug("Redis JWT revoke check fallback: %s", exc)
    return False


def decode_access_token(token: str) -> AuthenticatedUser:
    """Validate JWT signature, issuer, revocation state, and mandatory claims."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=JWT_ISSUER,
            options={"require": ["sub", "tid", "role", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token sesi tidak valid atau telah kedaluwarsa.",
        ) from exc

    jti = str(payload.get("jti", ""))
    if jti and is_jti_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi telah diakhiri. Silakan masuk kembali.",
        )

    return AuthenticatedUser(
        user_id=str(payload["sub"]),
        tenant_id=str(payload["tid"]),
        email=str(payload.get("email", "")),
        full_name=str(payload.get("name", "")),
        role=str(payload["role"]),
        jti=jti,
    )


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency enforcing valid Bearer JWT authentication."""
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi Bearer diperlukan.",
        )
    return decode_access_token(creds.credentials)


def consume_bridge_jti(jti: str, exp_ts: int) -> bool:
    """Atomically consume a single-use Better Auth bridge jti (returns True if newly claimed)."""
    cleaned = jti.strip()
    if not cleaned:
        return False
    now_ts = int(time.time())
    ttl_s = max(60, exp_ts - now_ts)
    replay_key = f"bridge:{cleaned}"

    with _REVOKED_LOCK:
        r_client = _REVOKED_REDIS

    if r_client is not None:
        try:
            # Atomic SET ... NX EX eliminates cross-replica replay TOCTOU race
            claimed = bool(
                r_client.set(
                    f"{_REVOKED_REDIS_PREFIX}{replay_key}",
                    "1",
                    ex=ttl_s,
                    nx=True,
                )
            )
            if not claimed:
                return False
            with _REVOKED_LOCK:
                _prune_revoked_jtis_locked(now_ts)
                _REVOKED_JTIS[replay_key] = exp_ts
                _REVOKED_JTIS.move_to_end(replay_key)
            return True
        except Exception as exc:
            if settings.is_production:
                logger.error("Redis bridge anti-replay unavailable in production: %s", exc)
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Layanan anti-replay sesi sementara tidak tersedia.",
                ) from exc
            logger.debug("Redis bridge anti-replay fallback to local lock: %s", exc)

    with _REVOKED_LOCK:
        _prune_revoked_jtis_locked(now_ts)
        existing_exp = _REVOKED_JTIS.get(replay_key)
        if existing_exp is not None and existing_exp > now_ts:
            return False
        _REVOKED_JTIS[replay_key] = exp_ts
        _REVOKED_JTIS.move_to_end(replay_key)
        return True


def verify_better_auth_bridge_token(token: str) -> BetterAuthBridgeClaims:
    """Verify single-use HS256 Better Auth server-to-server bridge assertion (atomic anti-replay)."""
    secret = settings.auth_bridge_secret.strip()
    if len(secret) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Jembatan autentikasi Better Auth belum dikonfigurasi pada server.",
        )

    cleaned = token.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header jembatan autentikasi Better Auth tidak ditemukan.",
        )

    try:
        payload = jwt.decode(
            cleaned,
            secret,
            algorithms=["HS256"],
            issuer=BETTER_AUTH_BRIDGE_ISSUER,
            audience=BETTER_AUTH_BRIDGE_AUDIENCE,
            options={"require": ["sub", "email", "jti", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token jembatan Better Auth tidak valid atau kedaluwarsa.",
        ) from exc

    iat = int(payload["iat"])
    exp = int(payload["exp"])
    ttl = exp - iat
    if ttl <= 0 or ttl > MAX_BRIDGE_TTL_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Masa berlaku token jembatan Better Auth melewati batas aman.",
        )

    jti = str(payload["jti"]).strip()
    if not jti or len(jti) > 128:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Klaim jti token jembatan tidak valid.",
        )

    if not consume_bridge_jti(jti, exp):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token jembatan sesi telah digunakan (replay ditolak).",
        )

    sub = str(payload["sub"]).strip()
    email = str(payload["email"]).strip().lower()
    full_name = str(payload.get("name") or "").strip() or email.split("@", 1)[0]
    if not sub or len(sub) > 128 or "@" not in email or len(email) > 255:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Klaim identitas Better Auth tidak valid.",
        )

    return BetterAuthBridgeClaims(
        external_auth_id=sub,
        email=email,
        full_name=full_name[:150],
        email_verified=bool(payload.get("email_verified", False)),
        jti=jti,
    )


async def verify_better_auth_bridge_token_async(token: str) -> BetterAuthBridgeClaims:
    """Non-blocking wrapper so Redis anti-replay I/O never stalls the asyncio event loop."""
    return await asyncio.to_thread(verify_better_auth_bridge_token, token)


def require_reviewer_role(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """Enforce workspace owner, instructor, or admin privilege for persisted settings & API keys."""
    if current_user.role not in REVIEWER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Hanya pemilik workspace, dosen, atau admin institusi yang dapat "
                "mengubah filter resmi, pengecualian sumber, atau API key."
            ),
        )
    return current_user


def sanitize_download_filename(filename: str, fallback: str = "document.pdf") -> str:
    """Strip path traversal, control chars, and CR/LF from filenames for Content-Disposition."""
    base = filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = _FILENAME_UNSAFE_RE.sub("_", base).strip(". ")
    return cleaned[:120] if cleaned else fallback


def build_content_disposition(filename: str, inline: bool = False) -> str:
    """Construct header-injection-safe Content-Disposition with RFC 5987 encoding."""
    safe = sanitize_download_filename(filename)
    disp = "inline" if inline else "attachment"
    return f'{disp}; filename="{safe}"; filename*=UTF-8\'\'{quote(safe)}'


def _validate_url_syntax_and_host(
    url: str,
    allowed_hosts: frozenset[str] | None,
    *,
    allow_http_hosts: frozenset[str] | None = None,
) -> tuple[str, int, ipaddress.IPv4Address | ipaddress.IPv6Address | None]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if parsed.username or parsed.password:
        raise ValueError("Userinfo credentials are not permitted in outbound URLs.")
    if not host:
        raise ValueError("Outbound URL is missing a hostname.")

    http_allowed = bool(
        parsed.scheme == "http"
        and allow_http_hosts is not None
        and host in {h.rstrip(".") for h in allow_http_hosts}
        and (host.endswith(".ac.id") or host.endswith(".go.id"))
    )
    if parsed.scheme == "https":
        if parsed.port not in (None, 443):
            raise ValueError("Only standard HTTPS port 443 is permitted.")
        port = 443
    elif http_allowed:
        if parsed.port not in (None, 80):
            raise ValueError("Only standard HTTP port 80 is permitted for allowlisted academic hosts.")
        port = 80
    else:
        raise ValueError("Only HTTPS outbound requests are permitted.")

    if host in {
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",  # noqa: S104
        "169.254.169.254",
        "metadata.google.internal",
    } or host.endswith(".localhost") or host.endswith(".internal"):
        raise ValueError("Blocked SSRF target host.")
    if allowed_hosts is not None and host not in allowed_hosts:
        raise ValueError(f"Host '{host}' is not in the outbound allowlist.")

    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        _assert_public_ip(ip_obj)
    elif _NUMERIC_OR_HEX_HOST_RE.match(host):
        # Reject integer/hex/octal IPv4 encodings (e.g. 0x7f000001, 2130706433, 0177.0.0.1)
        raise ValueError("Non-standard numeric or hexadecimal IP hostnames are not permitted.")
    return (host, port, ip_obj)


def validate_outbound_url(
    url: str,
    allowed_hosts: frozenset[str] | None = None,
    *,
    allow_http_hosts: frozenset[str] | None = None,
) -> str:
    """Strict fail-closed synchronous SSRF guard blocking non-global IPs, CGNAT, hex IPs & metadata."""
    host, port, ip_obj = _validate_url_syntax_and_host(
        url, allowed_hosts, allow_http_hosts=allow_http_hosts
    )
    if ip_obj is not None:
        return url

    try:
        addrinfos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"DNS resolution failed for outbound host '{host}'.") from exc

    if not addrinfos:
        raise ValueError(f"No DNS records returned for outbound host '{host}'.")
    for info in addrinfos:
        _assert_public_ip(ipaddress.ip_address(info[4][0]))
    return url


async def resolve_outbound_url_pinned_async(
    url: str,
    allowed_hosts: frozenset[str] | None = None,
    *,
    allow_http_hosts: frozenset[str] | None = None,
    resolve_dns: bool = True,
) -> tuple[str, str, str | None]:
    """Validate URL and return (url, normalized_host, pinned_public_ip) to block DNS rebinding."""
    host, port, ip_obj = _validate_url_syntax_and_host(
        url, allowed_hosts, allow_http_hosts=allow_http_hosts
    )
    if ip_obj is not None:
        return (url, host, str(ip_obj))
    if not resolve_dns:
        return (url, host, None)

    loop = asyncio.get_running_loop()
    try:
        addrinfos = await loop.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise ValueError(f"DNS resolution failed for outbound host '{host}'.") from exc

    if not addrinfos:
        raise ValueError(f"No DNS records returned for outbound host '{host}'.")
    pinned_ip: str | None = None
    for info in addrinfos:
        resolved_ip = ipaddress.ip_address(info[4][0])
        _assert_public_ip(resolved_ip)
        if pinned_ip is None:
            pinned_ip = str(resolved_ip)
    return (url, host, pinned_ip)


async def validate_outbound_url_async(
    url: str,
    allowed_hosts: frozenset[str] | None = None,
    *,
    allow_http_hosts: frozenset[str] | None = None,
    resolve_dns: bool = True,
) -> str:
    """Async non-blocking fail-closed SSRF guard using event-loop getaddrinfo."""
    validated_url, _, _ = await resolve_outbound_url_pinned_async(
        url,
        allowed_hosts,
        allow_http_hosts=allow_http_hosts,
        resolve_dns=resolve_dns,
    )
    return validated_url


def _assert_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if isinstance(ip_obj, ipaddress.IPv6Address):
        for net in _BLOCKED_IPV6_NETWORKS:
            if ip_obj in net:
                raise ValueError(f"Blocked NAT64/SIIT translated IPv6 address: {ip_obj}")
        if ip_obj.ipv4_mapped is not None:
            ip_obj = ip_obj.ipv4_mapped
        elif ip_obj.sixtofour is not None:
            _assert_public_ip(ip_obj.sixtofour)
        elif ip_obj.teredo is not None:
            _assert_public_ip(ip_obj.teredo[0])
            _assert_public_ip(ip_obj.teredo[1])
    if (
        not ip_obj.is_global
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise ValueError(f"Blocked non-global IP address: {ip_obj}")
