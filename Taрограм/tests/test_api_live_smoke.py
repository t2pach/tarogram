from __future__ import annotations

import os

import httpx
import pytest

RUN_LIVE = os.getenv("RUN_LIVE_HOROSCOPE_API", "").lower() in {"1", "true", "yes"}


pytestmark = pytest.mark.skipif(
    not RUN_LIVE,
    reason="Set RUN_LIVE_HOROSCOPE_API=1 to hit real APIs",
)


@pytest.mark.asyncio
async def test_astroway_live_daily_ru():
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            "https://api.astroway.info/v1/public/horoscope/daily",
            params={"sign": "aries", "lang": "ru"},
            headers={"User-Agent": "TarogramBot/1.0-tests"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("ok") is True
    assert body["data"]["horoscope"]


@pytest.mark.asyncio
async def test_aztro_still_down():
    async with httpx.AsyncClient(timeout=8) as client:
        resp = await client.post(
            "https://aztro.sameerkumar.website/",
            params={"sign": "aries", "day": "today"},
        )
    assert resp.status_code >= 400
