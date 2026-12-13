
from datetime import datetime, timezone
from sqlalchemy import select
from app.domain.models import HoroscopeCache
from app.infra.db import SessionLocal
from app.core.config import settings
import httpx, asyncio

AZTRO_URL = "https://aztro.sameerkumar.website/"

async def map_scope(scope: str) -> str:
    # daily|weekly|monthly -> day parameter or internal
    return "today" if scope == "daily" else "today"

async def fetch_aztro(sign: str, scope: str) -> dict | None:
    # Only daily supported directly; weekly/monthly use internal texts
    if scope != "daily":
        return None
    params = {"sign": sign, "day": "today"}
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.post(AZTRO_URL, params=params)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "sign": sign,
                    "scope": scope,
                    "date_key": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "title": f"{sign.title()} — ежедневный гороскоп",
                    "text": data.get("description",""),
                    "source": "api",
                }
    except Exception:
        return None
    return None

async def get(sign: str, scope: str, date_key: str) -> dict:
    async with SessionLocal() as session:
        stmt = select(HoroscopeCache).where(
            HoroscopeCache.sign == sign,
            HoroscopeCache.scope == scope,
            HoroscopeCache.date_key == date_key
        )
        res = await session.execute(stmt)
        row = res.scalar_one_or_none()
        if row:
            return {
                "sign": row.sign, "scope": row.scope, "date_key": row.date_key,
                "title": row.title, "text": row.text, "source": row.source,
            }

    if not settings.force_internal_horoscopes:
        api = await fetch_aztro(sign, scope)
        if api:
            # store cache
            async with SessionLocal() as session:
                obj = HoroscopeCache(
                    sign=api["sign"], scope=api["scope"], date_key=api["date_key"],
                    title=api["title"], text=api["text"], source="api"
                )
                session.add(obj); await session.commit()
            return api

    # Fallback internal minimal texts
    text = f"{sign.title()}: день подходит для спокойных дел и наведения порядка. Доверяйте интуиции."
    title = f"{sign.title()} — { 'ежедневный' if scope=='daily' else 'гороскоп' }"
    data = {"sign": sign, "scope": scope, "date_key": date_key, "title": title, "text": text, "source": "internal"}
    async with SessionLocal() as session:
        obj = HoroscopeCache(sign=sign, scope=scope, date_key=date_key, title=title, text=text, source="internal")
        session.add(obj); await session.commit()
    return data
