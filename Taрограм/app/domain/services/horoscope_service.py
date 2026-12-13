from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.domain.models import HoroscopeCache
from app.infra.db import SessionLocal
from app.infra.redis_client import cache_get, cache_set

AZTRO_URL = "https://aztro.sameerkumar.website/"

INTERNAL_TEMPLATES = {
    "daily": "{sign}: день подходит для спокойных дел и наведения порядка. Доверяйте интуиции.",
    "weekly": "{sign}: на этой неделе важны последовательность и внимание к близким. Не берите лишнего.",
    "monthly": "{sign}: месяц благоприятен для долгосрочных планов. Закладывайте привычки, которые хотите сохранить.",
}

SCOPE_TITLES = {
    "daily": "ежедневный гороскоп",
    "weekly": "еженедельный гороскоп",
    "monthly": "ежемесячный гороскоп",
}


def date_key_for(scope: str, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    if scope == "weekly":
        iso = now.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if scope == "monthly":
        return f"{now.year}-{now.month:02d}"
    return now.strftime("%Y-%m-%d")


def normalize_scope(scope: str) -> str:
    scope = (scope or "daily").lower()
    return scope if scope in SCOPE_TITLES else "daily"


async def fetch_aztro(sign: str, scope: str) -> dict | None:
    # Aztro publicly supports day-scoped daily forecasts.
    if scope != "daily":
        return None
    cache_key = f"aztro:{sign}:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    cached = await cache_get(cache_key)
    if cached:
        try:
            return json.loads(cached)
        except json.JSONDecodeError:
            pass

    params = {"sign": sign, "day": "today"}
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.post(AZTRO_URL, params=params)
            if resp.status_code != 200:
                return None
            data = resp.json()
            payload = {
                "sign": sign,
                "scope": scope,
                "date_key": date_key_for("daily"),
                "title": f"{sign.title()} — {SCOPE_TITLES['daily']}",
                "text": data.get("description", ""),
                "source": "api",
            }
            await cache_set(cache_key, json.dumps(payload, ensure_ascii=False))
            return payload
    except Exception:
        return None


def _internal(sign: str, scope: str, date_key: str) -> dict:
    template = INTERNAL_TEMPLATES.get(scope, INTERNAL_TEMPLATES["daily"])
    return {
        "sign": sign,
        "scope": scope,
        "date_key": date_key,
        "title": f"{sign.title()} — {SCOPE_TITLES.get(scope, 'гороскоп')}",
        "text": template.format(sign=sign.title()),
        "source": "internal",
    }


async def get(sign: str, scope: str, date_key: str | None = None) -> dict:
    scope = normalize_scope(scope)
    date_key = date_key or date_key_for(scope)

    async with SessionLocal() as session:
        stmt = select(HoroscopeCache).where(
            HoroscopeCache.sign == sign,
            HoroscopeCache.scope == scope,
            HoroscopeCache.date_key == date_key,
        )
        row = (await session.execute(stmt)).scalar_one_or_none()
        if row:
            return {
                "sign": row.sign,
                "scope": row.scope,
                "date_key": row.date_key,
                "title": row.title,
                "text": row.text,
                "source": row.source,
            }

    if not settings.force_internal_horoscopes:
        api = await fetch_aztro(sign, scope)
        if api:
            async with SessionLocal() as session:
                session.add(
                    HoroscopeCache(
                        sign=api["sign"],
                        scope=api["scope"],
                        date_key=api["date_key"],
                        title=api["title"],
                        text=api["text"],
                        source="api",
                    )
                )
                await session.commit()
            return api

    data = _internal(sign, scope, date_key)
    async with SessionLocal() as session:
        session.add(
            HoroscopeCache(
                sign=data["sign"],
                scope=data["scope"],
                date_key=data["date_key"],
                title=data["title"],
                text=data["text"],
                source="internal",
            )
        )
        await session.commit()
    return data
