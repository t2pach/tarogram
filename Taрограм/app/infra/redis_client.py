from __future__ import annotations

import redis.asyncio as redis

from app.core.config import settings

redis_client = redis.from_url(settings.redis_url, decode_responses=True)


async def cache_get(key: str) -> str | None:
    try:
        return await redis_client.get(key)
    except Exception:
        return None


async def cache_set(key: str, value: str, ttl_seconds: int = 21600) -> None:
    try:
        await redis_client.set(key, value, ex=ttl_seconds)
    except Exception:
        # Cache is best-effort; app continues without Redis.
        return
