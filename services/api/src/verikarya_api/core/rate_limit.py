"""Pluggable sliding-window rate limiter (In-Memory LRU + optional Redis ZSET)."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import math
import secrets
import time
from collections import OrderedDict, deque
from typing import Any, Protocol

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from .config import settings

logger = logging.getLogger(__name__)


class RateLimiterBackend(Protocol):
    """Uniform contract for in-memory LRU and distributed Redis rate limiters."""

    def check(self, key: str, now_s: float | None = None) -> tuple[bool, int]: ...
    def reset(self) -> None: ...


class SlidingWindowRateLimiter:
    """LRU-bounded sliding window rate limiter preventing unbounded memory OOM."""

    def __init__(
        self,
        max_requests: int = 120,
        window_seconds: int = 60,
        max_keys: int = 10_000,
    ) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self.max_keys = max(100, max_keys)
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, key: str, now_s: float | None = None) -> tuple[bool, int]:
        now = time.monotonic() if now_s is None else now_s
        if not math.isfinite(now) or now < 0:
            raise ValueError("Invalid timestamp")
        cutoff = now - self.window_seconds

        dq = self._buckets.get(key)
        if dq is not None:
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                del self._buckets[key]
                dq = None
            else:
                self._buckets.move_to_end(key)

        if dq is not None and len(dq) >= self.max_requests:
            retry_after = max(1, math.ceil((dq[0] + self.window_seconds) - now))
            return (False, retry_after)

        if dq is None:
            while len(self._buckets) >= self.max_keys:
                self._buckets.popitem(last=False)
            dq = deque()
            self._buckets[key] = dq

        dq.append(now)
        return (True, 0)

    def reset(self) -> None:
        self._buckets.clear()


_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local cutoff = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local window = tonumber(ARGV[4])
local member = ARGV[5]

redis.call('ZREMRANGEBYSCORE', key, 0, cutoff)
local count = redis.call('ZCARD', key)
if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local oldest_ts = now
    if oldest and #oldest >= 2 then
        oldest_ts = tonumber(oldest[2])
    end
    local retry = math.ceil((oldest_ts + window) - now)
    if retry < 1 then retry = 1 end
    return {0, retry}
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, window + 2)
return {1, 0}
"""


class RedisSlidingWindowRateLimiter:
    """Distributed atomic Redis ZSET sliding window limiter with local fallback."""

    def __init__(
        self,
        redis_client: Any,
        *,
        max_requests: int = 120,
        window_seconds: int = 60,
        prefix: str = "vk:rl",
    ) -> None:
        self._redis = redis_client
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self.prefix = prefix
        self._fallback = SlidingWindowRateLimiter(
            max_requests=self.max_requests,
            window_seconds=self.window_seconds,
        )

    def check(self, key: str, now_s: float | None = None) -> tuple[bool, int]:
        now = time.time() if now_s is None else now_s
        if not math.isfinite(now) or now < 0:
            raise ValueError("Invalid timestamp")
        cutoff = now - self.window_seconds
        redis_key = f"{self.prefix}:{key}"
        member = f"{now:.6f}:{secrets.token_hex(4)}"

        try:
            if hasattr(self._redis, "eval"):
                res = self._redis.eval(
                    _REDIS_SLIDING_WINDOW_LUA,
                    1,
                    redis_key,
                    f"{now:.6f}",
                    f"{cutoff:.6f}",
                    str(self.max_requests),
                    str(self.window_seconds),
                    member,
                )
                allowed_flag = int(res[0]) == 1
                retry_val = int(res[1])
                return (allowed_flag, retry_val)

            pipe = self._redis.pipeline()
            pipe.zremrangebyscore(redis_key, 0.0, cutoff)
            pipe.zcard(redis_key)
            pipe.zrange(redis_key, 0, 0, withscores=True)
            _, count_raw, oldest_raw = pipe.execute()
            count = int(count_raw)
            if count >= self.max_requests:
                oldest_ts = now
                if oldest_raw and len(oldest_raw[0]) >= 2:
                    oldest_ts = float(oldest_raw[0][1])
                retry_after = max(
                    1, math.ceil((oldest_ts + self.window_seconds) - now)
                )
                return (False, retry_after)

            write_pipe = self._redis.pipeline()
            write_pipe.zadd(redis_key, {member: now})
            write_pipe.expire(redis_key, self.window_seconds + 2)
            write_pipe.execute()
            return (True, 0)
        except Exception as exc:
            logger.warning(
                "Redis rate limiter unavailable (%s); falling back to local LRU.",
                exc,
            )
            return self._fallback.check(key, now_s=now)

    def reset(self) -> None:
        self._fallback.reset()


def build_rate_limiter(
    *,
    max_requests: int,
    window_seconds: int,
    redis_url: str = "",
    prefix: str = "vk:rl",
) -> RateLimiterBackend:
    """Instantiate Redis limiter when VERIKARYA_REDIS_URL is configured, else LRU."""
    cleaned_url = redis_url.strip()
    if cleaned_url:
        try:
            import redis

            client = redis.Redis.from_url(
                cleaned_url,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
                decode_responses=True,
            )
            return RedisSlidingWindowRateLimiter(
                client,
                max_requests=max_requests,
                window_seconds=window_seconds,
                prefix=prefix,
            )
        except Exception as exc:
            logger.warning(
                "Redis client unavailable for %s (%s); using in-memory LRU.",
                prefix,
                exc,
            )
    return SlidingWindowRateLimiter(
        max_requests=max_requests,
        window_seconds=window_seconds,
    )


def _is_trusted_proxy(ip_str: str) -> bool:
    trusted = settings.trusted_proxy_set
    if ip_str in trusted:
        return True
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    for entry in trusted:
        if "/" not in entry:
            continue
        try:
            if ip_obj in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


def _resolve_client_key(request: Request) -> str:
    peer_ip = request.client.host if request.client else "unknown"
    if _is_trusted_proxy(peer_ip):
        xff = request.headers.get("x-forwarded-for", "").strip()
        if xff:
            # Take rightmost hop not in trusted_proxies to resist spoofed XFF
            hops = [h.strip() for h in xff.split(",") if h.strip()]
            for hop in reversed(hops):
                if not _is_trusted_proxy(hop):
                    return hop
    return peer_ip


_AUTH_SENSITIVE_PATHS = frozenset({"/v1/auth/login", "/v1/auth/register"})
_EXEMPT_PROBE_PATHS = frozenset({"/v1/health", "/v1/ready"})


async def _check_limiter_async(
    limiter: RateLimiterBackend, key: str
) -> tuple[bool, int]:
    """Offload synchronous Redis network I/O so it never blocks the event loop."""
    if isinstance(limiter, RedisSlidingWindowRateLimiter):
        return await asyncio.to_thread(limiter.check, key)
    return limiter.check(key)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Attach HTTP 429 + Retry-After protection across API & auth routes."""

    def __init__(
        self,
        app: object,
        limiter: RateLimiterBackend,
        auth_limiter: RateLimiterBackend | None = None,
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.limiter = limiter
        self.auth_limiter: RateLimiterBackend = (
            auth_limiter
            or SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
        )

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method == "OPTIONS" or request.url.path in _EXEMPT_PROBE_PATHS:
            return await call_next(request)
        client_key = _resolve_client_key(request)
        if request.method == "POST" and request.url.path in _AUTH_SENSITIVE_PATHS:
            auth_ok, auth_retry = await _check_limiter_async(
                self.auth_limiter, f"auth:{client_key}"
            )
            if not auth_ok:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": (
                            "Terlalu banyak percobaan autentikasi (HTTP 429). "
                            "Coba lagi setelah beberapa saat."
                        ),
                        "retry_after_seconds": auth_retry,
                    },
                    headers={"Retry-After": str(auth_retry)},
                )
        allowed, retry_after = await _check_limiter_async(
            self.limiter, client_key
        )
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": (
                        "Batas permintaan sementara tercapai (HTTP 429). "
                        "Coba lagi beberapa saat."
                    ),
                    "retry_after_seconds": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
