"""Taskiq 0.13.0 + taskiq-redis 1.2.4 broker bound to dedicated noeviction redis-queue."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from taskiq import AsyncBroker, InMemoryBroker
from taskiq_redis import ListQueueBroker

from ..core.config import settings

logger = logging.getLogger(__name__)


def is_distributed_queue_enabled() -> bool:
    """Return True when dedicated redis-queue URL is configured for distributed workers."""
    return bool(settings.redis_queue_url.strip())


def build_taskiq_broker(redis_queue_url: str | None = None) -> AsyncBroker:
    """Build ListQueueBroker on redis-queue (noeviction + AOF) or InMemoryBroker for local dev."""
    url = (
        settings.redis_queue_url.strip()
        if redis_queue_url is None
        else redis_queue_url.strip()
    )
    if url:
        return ListQueueBroker(url=url, queue_name="verikarya:scan_queue")
    return InMemoryBroker()


broker: AsyncBroker = build_taskiq_broker()


def job_pubsub_channel(job_id: str) -> str:
    return f"vk:job:{job_id}:events"


async def publish_job_event_redis(
    job_id: str,
    event_name: str,
    payload: dict[str, object],
    *,
    redis_queue_url: str | None = None,
) -> bool:
    """Publish SSE job lifecycle event onto redis-queue Pub/Sub for multi-replica delivery."""
    url = (
        settings.redis_queue_url.strip()
        if redis_queue_url is None
        else redis_queue_url.strip()
    )
    if not url:
        return False
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(url, decode_responses=True)
        try:
            msg = json.dumps({"event": event_name, "data": payload}, ensure_ascii=False)
            await client.publish(job_pubsub_channel(job_id), msg)
            return True
        finally:
            await client.aclose()
    except Exception as exc:
        logger.debug("Redis PubSub publish skipped for job %s: %s", job_id, exc)
        return False


async def subscribe_job_events_redis(
    job_id: str,
    *,
    heartbeat_seconds: float = 15.0,
    redis_queue_url: str | None = None,
) -> AsyncIterator[tuple[str, dict[str, Any]] | None]:
    """Subscribe to redis-queue Pub/Sub for cross-replica live SSE events."""
    url = (
        settings.redis_queue_url.strip()
        if redis_queue_url is None
        else redis_queue_url.strip()
    )
    if not url:
        return

    import asyncio

    import redis.asyncio as aioredis

    client = aioredis.from_url(url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(job_pubsub_channel(job_id))
    try:
        while True:
            try:
                raw_msg = await asyncio.wait_for(
                    pubsub.get_message(ignore_subscribe_messages=True, timeout=heartbeat_seconds),
                    timeout=heartbeat_seconds + 1.0,
                )
            except TimeoutError:
                yield None
                continue
            if not raw_msg or raw_msg.get("type") != "message":
                yield None
                continue
            data_str = raw_msg.get("data")
            if not isinstance(data_str, str):
                continue
            try:
                parsed = json.loads(data_str)
            except ValueError:
                continue
            ev_name = str(parsed.get("event", "message"))
            ev_data = parsed.get("data", {})
            if isinstance(ev_data, dict):
                yield (ev_name, ev_data)
                if ev_name in ("complete", "error"):
                    break
    finally:
        await pubsub.unsubscribe(job_pubsub_channel(job_id))
        await pubsub.aclose()
        await client.aclose()
