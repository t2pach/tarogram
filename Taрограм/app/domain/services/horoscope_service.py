from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.domain.models import HoroscopeCache
from app.infra.db import SessionLocal
from app.infra.redis_client import cache_get, cache_set

logger = logging.getLogger("app.horoscope")

ASTROWAY_URL = "https://api.astroway.info/v1/public/horoscope/{scope}"
FREE_HOROSCOPE_URL = "https://freehoroscopeapi.com/api/v1/get-horoscope/{scope}"
HTTP_TIMEOUT = 8.0
USER_AGENT = "TarogramBot/1.0 (+https://github.com/t2pach/tarogram)"

SCOPE_TITLES = {
    "daily": "ежедневный гороскоп",
    "weekly": "еженедельный гороскоп",
    "monthly": "ежемесячный гороскоп",
}

# TTL: daily ~26h, weekly ~8d, monthly ~32d — slightly past period end.
SCOPE_TTL = {
    "daily": 26 * 3600,
    "weekly": 8 * 24 * 3600,
    "monthly": 32 * 24 * 3600,
}

INTERNAL_BY_SIGN = {
    "aries": {
        "daily": "Овен, сегодня важно направить энергию в одно дело, а не распыляться. Доверяйте первому импульсу, но проверьте детали перед решением.",
        "weekly": "Овен, неделя про лидерство и инициативу. Начните то, что откладывали, и берегите силы к выходным.",
        "monthly": "Овен, месяц благоприятен для смелых шагов. Зафиксируйте одну большую цель и двигайтесь к ней шаг за шагом.",
    },
    "taurus": {
        "daily": "Телец, день для стабильности и практичных дел. Приятные мелочи укрепят ресурс лучше громких обещаний.",
        "weekly": "Телец, на этой неделе цените ритм и качество. Финансы и быт подскажут, где нужна ясность.",
        "monthly": "Телец, месяц укрепляет фундамент. Инвестируйте в то, что приносит спокойствие и долгий результат.",
    },
    "gemini": {
        "daily": "Близнецы, день общения и идей. Запишите мысли — одна из них станет полезным планом.",
        "weekly": "Близнецы, неделя диалогов и обучения. Не бойтесь менять маршрут, если появится более ясная дорога.",
        "monthly": "Близнецы, месяц расширяет кругозор. Выберите 1–2 темы для углубления вместо десятка поверхностных.",
    },
    "cancer": {
        "daily": "Рак, сегодня важны дом и эмоции. Забота о себе поможет яснее слышать интуицию.",
        "weekly": "Рак, неделя про близких и внутреннюю опору. Границы — тоже форма заботы.",
        "monthly": "Рак, месяц мягких, но важных перемен в личном. Доверяйте чувствам и оформляйте их в решения.",
    },
    "leo": {
        "daily": "Лев, день для творчества и тёплого внимания. Покажите себя без давления на других.",
        "weekly": "Лев, неделя признания и вдохновения. Делитесь идеями, но оставляйте пространство для отдыха.",
        "monthly": "Лев, месяц усиливает харизму и проекты «для души». Выберите сцену, где вы действительно хотите сиять.",
    },
    "virgo": {
        "daily": "Дева, день порядка и точности. Маленькая системная правка даст больше, чем большой рывок.",
        "weekly": "Дева, неделя анализа и здоровья. Упростите процессы — эффективность вырастет сама.",
        "monthly": "Дева, месяц полезен для привычек и работы над деталями. Доведите до конца одно важное дело.",
    },
    "libra": {
        "daily": "Весы, день баланса и дипломатии. Ищите решения, где выигрывают обе стороны.",
        "weekly": "Весы, неделя отношений и эстетики. Красота вокруг поддержит ясность выбора.",
        "monthly": "Весы, месяц про гармонию и честные договорённости. Не жертвуйте собой ради ложного мира.",
    },
    "scorpio": {
        "daily": "Скорпион, день глубины и честности с собой. То, что скрыто, сегодня легче прояснить.",
        "weekly": "Скорпион, неделя трансформации. Отпустите контроль там, где он уже не служит цели.",
        "monthly": "Скорпион, месяц силы и обновления. Вложите энергию в то, что действительно важно лично вам.",
    },
    "sagittarius": {
        "daily": "Стрелец, день движения и оптимизма. Новый взгляд на привычное откроет возможности.",
        "weekly": "Стрелец, неделя путешествий идей. Учитесь и делитесь — это ваш ресурс роста.",
        "monthly": "Стрелец, месяц расширения горизонтов. Запланируйте шаг, который приблизит большую мечту.",
    },
    "capricorn": {
        "daily": "Козерог, день дисциплины и результата. Сосредоточьтесь на главном — лишнее подождёт.",
        "weekly": "Козерог, неделя структуры и ответственности. Маленький прогресс каждый день складывается в победу.",
        "monthly": "Козерог, месяц карьеры и долгосрочных планов. Закрепите привычки, которые хотите сохранить год.",
    },
    "aquarius": {
        "daily": "Водолей, день оригинальных решений. Нестандартный подход сработает лучше шаблона.",
        "weekly": "Водолей, неделя сообщества и идей будущего. Найдите единомышленников или станьте ими.",
        "monthly": "Водолей, месяц инноваций и свободы. Обновите то, что давно стало тесным.",
    },
    "pisces": {
        "daily": "Рыбы, день интуиции и творчества. Прислушайтесь к тихим сигналам — они точны.",
        "weekly": "Рыбы, неделя вдохновения и мягкой силы. Мечты нуждаются в одном конкретном шаге.",
        "monthly": "Рыбы, месяц исцеления и воображения. Берегите ресурс и оформляйте фантазии в дело.",
    },
}

GENERIC_INTERNAL = {
    "daily": "{sign}: день подходит для спокойных дел и наведения порядка. Доверяйте интуиции.",
    "weekly": "{sign}: на этой неделе важны последовательность и внимание к близким. Не берите лишнего.",
    "monthly": "{sign}: месяц благоприятен для долгосрочных планов. Закладывайте привычки, которые хотите сохранить.",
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


def normalize_sign(sign: str) -> str:
    return (sign or "").strip().lower()


def _redis_key(provider: str, sign: str, scope: str, date_key: str) -> str:
    return f"hs:{provider}:{sign}:{scope}:{date_key}"


def _payload(sign: str, scope: str, date_key: str, text: str, source: str) -> dict:
    return {
        "sign": sign,
        "scope": scope,
        "date_key": date_key,
        "title": f"{sign.title()} — {SCOPE_TITLES.get(scope, 'гороскоп')}",
        "text": (text or "").strip(),
        "source": source,
    }


async def _from_redis(provider: str, sign: str, scope: str, date_key: str) -> dict | None:
    raw = await cache_get(_redis_key(provider, sign, scope, date_key))
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("text"):
            return data
    except json.JSONDecodeError:
        return None
    return None


async def _to_redis(provider: str, sign: str, scope: str, date_key: str, payload: dict) -> None:
    ttl = SCOPE_TTL.get(scope, SCOPE_TTL["daily"])
    await cache_set(
        _redis_key(provider, sign, scope, date_key),
        json.dumps(payload, ensure_ascii=False),
        ttl_seconds=ttl,
    )


async def fetch_astroway(sign: str, scope: str, date_key: str) -> dict | None:
    """Primary free API: daily/weekly/monthly, Russian, no key (rate-limited; cache heavily)."""
    cached = await _from_redis("astroway", sign, scope, date_key)
    if cached:
        return cached

    url = ASTROWAY_URL.format(scope=scope)
    params = {"sign": sign, "lang": settings.horoscope_lang}
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url, params=params)
            if resp.status_code != 200:
                logger.warning("AstroWay HTTP %s for %s/%s", resp.status_code, sign, scope)
                return None
            body = resp.json()
            data = body.get("data") if isinstance(body, dict) else None
            text = (data or {}).get("horoscope") if isinstance(data, dict) else None
            if not text:
                return None
            payload = _payload(sign, scope, date_key, text, "api:astroway")
            await _to_redis("astroway", sign, scope, date_key, payload)
            return payload
    except Exception:
        logger.exception("AstroWay request failed for %s/%s", sign, scope)
        return None


async def fetch_freehoroscope(sign: str, scope: str, date_key: str) -> dict | None:
    """Secondary free API (English). Used only if AstroWay is down."""
    cached = await _from_redis("freehs", sign, scope, date_key)
    if cached:
        return cached

    url = FREE_HOROSCOPE_URL.format(scope=scope)
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url, params={"sign": sign})
            if resp.status_code != 200:
                logger.warning("FreeHoroscopeAPI HTTP %s for %s/%s", resp.status_code, sign, scope)
                return None
            body = resp.json()
            data = body.get("data") if isinstance(body, dict) else None
            text = (data or {}).get("horoscope") if isinstance(data, dict) else None
            if not text:
                return None
            payload = _payload(sign, scope, date_key, text, "api:freehoroscope")
            await _to_redis("freehs", sign, scope, date_key, payload)
            return payload
    except Exception:
        logger.exception("FreeHoroscopeAPI request failed for %s/%s", sign, scope)
        return None


def _internal(sign: str, scope: str, date_key: str) -> dict:
    by_sign = INTERNAL_BY_SIGN.get(sign, {})
    text = by_sign.get(scope) or GENERIC_INTERNAL.get(scope, GENERIC_INTERNAL["daily"]).format(
        sign=sign.title()
    )
    return _payload(sign, scope, date_key, text, "internal")


async def _from_db(sign: str, scope: str, date_key: str) -> dict | None:
    async with SessionLocal() as session:
        stmt = select(HoroscopeCache).where(
            HoroscopeCache.sign == sign,
            HoroscopeCache.scope == scope,
            HoroscopeCache.date_key == date_key,
        )
        row = (await session.execute(stmt)).scalar_one_or_none()
        if not row:
            return None
        return {
            "sign": row.sign,
            "scope": row.scope,
            "date_key": row.date_key,
            "title": row.title,
            "text": row.text,
            "source": row.source,
        }


async def _save_db(payload: dict) -> None:
    async with SessionLocal() as session:
        existing = (
            await session.execute(
                select(HoroscopeCache).where(
                    HoroscopeCache.sign == payload["sign"],
                    HoroscopeCache.scope == payload["scope"],
                    HoroscopeCache.date_key == payload["date_key"],
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.title = payload["title"]
            existing.text = payload["text"]
            existing.source = payload["source"]
        else:
            session.add(
                HoroscopeCache(
                    sign=payload["sign"],
                    scope=payload["scope"],
                    date_key=payload["date_key"],
                    title=payload["title"],
                    text=payload["text"],
                    source=payload["source"],
                )
            )
        await session.commit()


async def get(sign: str, scope: str, date_key: str | None = None) -> dict:
    """Resolve horoscope: Postgres → Redis/API (AstroWay → FreeHoroscope) → local fallback."""
    sign = normalize_sign(sign)
    scope = normalize_scope(scope)
    date_key = date_key or date_key_for(scope)

    cached = await _from_db(sign, scope, date_key)
    if cached:
        return cached

    if not settings.force_internal_horoscopes:
        for fetcher in (fetch_astroway, fetch_freehoroscope):
            api = await fetcher(sign, scope, date_key)
            if api and api.get("text"):
                await _save_db(api)
                return api

    data = _internal(sign, scope, date_key)
    await _save_db(data)
    # Also warm Redis so repeated fallbacks stay cheap if DB is slow.
    await _to_redis("internal", sign, scope, date_key, data)
    return data
