from __future__ import annotations

from app.infra.redis_client import cache_get, cache_set

_PREFIX = "ui:await:"
_TTL = 15 * 60


async def set_awaiting(telegram_id: int, action: str) -> None:
    await cache_set(f"{_PREFIX}{telegram_id}", action, ttl_seconds=_TTL)


async def get_awaiting(telegram_id: int) -> str | None:
    return await cache_get(f"{_PREFIX}{telegram_id}")


async def clear_awaiting(telegram_id: int) -> None:
    from app.infra.redis_client import redis_client

    try:
        await redis_client.delete(f"{_PREFIX}{telegram_id}")
    except Exception:
        return
