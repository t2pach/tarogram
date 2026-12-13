from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.domain.services import horoscope_service as hs


@pytest.mark.parametrize(
    "scope,expected_prefix",
    [
        ("daily", None),
        ("weekly", "W"),
        ("monthly", None),
    ],
)
def test_date_key_for(scope, expected_prefix):
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    key = hs.date_key_for(scope, now)
    if scope == "daily":
        assert key == "2026-12-13"
    elif scope == "weekly":
        assert key.startswith("2026-W")
        assert expected_prefix in key
    else:
        assert key == "2026-12"


def test_normalize_scope_and_sign():
    assert hs.normalize_scope("WEEKLY") == "weekly"
    assert hs.normalize_scope("nope") == "daily"
    assert hs.normalize_sign(" Aries ") == "aries"


def test_internal_fallback_russian():
    data = hs._internal("leo", "daily", "2026-12-13")
    assert data["source"] == "internal"
    assert "Лев" in data["text"] or "лев" in data["text"].lower()
    assert data["scope"] == "daily"


@pytest.mark.asyncio
async def test_fetch_astroway_success():
    payload_body = {
        "ok": True,
        "data": {"sign": "aries", "period": "daily", "horoscope": "Тестовый прогноз Овна."},
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = payload_body

    mock_client = AsyncMock()
    mock_client.get.return_value = mock_resp
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch.object(hs, "cache_get", AsyncMock(return_value=None)),
        patch.object(hs, "cache_set", AsyncMock()) as cache_set,
        patch("httpx.AsyncClient", return_value=mock_client),
    ):
        result = await hs.fetch_astroway("aries", "daily", "2026-12-13")

    assert result is not None
    assert result["source"] == "api:astroway"
    assert "Овна" in result["text"]
    cache_set.assert_awaited()


@pytest.mark.asyncio
async def test_fetch_astroway_http_error():
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_client = AsyncMock()
    mock_client.get.return_value = mock_resp
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch.object(hs, "cache_get", AsyncMock(return_value=None)),
        patch("httpx.AsyncClient", return_value=mock_client),
    ):
        assert await hs.fetch_astroway("aries", "daily", "2026-12-13") is None


@pytest.mark.asyncio
async def test_get_uses_fallback_chain():
    """DB miss → AstroWay fail → FreeHoroscope fail → internal."""
    with (
        patch.object(hs, "_from_db", AsyncMock(return_value=None)),
        patch.object(hs, "fetch_astroway", AsyncMock(return_value=None)),
        patch.object(hs, "fetch_freehoroscope", AsyncMock(return_value=None)),
        patch.object(hs, "_save_db", AsyncMock()) as save_db,
        patch.object(hs, "_to_redis", AsyncMock()),
        patch("app.domain.services.horoscope_service.settings") as mock_settings,
    ):
        mock_settings.force_internal_horoscopes = False
        data = await hs.get("pisces", "weekly", "2026-W50")

    assert data["source"] == "internal"
    assert data["sign"] == "pisces"
    assert data["scope"] == "weekly"
    save_db.assert_awaited()


@pytest.mark.asyncio
async def test_get_prefers_astroway():
    api = {
        "sign": "gemini",
        "scope": "daily",
        "date_key": "2026-12-13",
        "title": "Gemini — ежедневный гороскоп",
        "text": "Прогноз из AstroWay",
        "source": "api:astroway",
    }
    with (
        patch.object(hs, "_from_db", AsyncMock(return_value=None)),
        patch.object(hs, "fetch_astroway", AsyncMock(return_value=api)),
        patch.object(hs, "fetch_freehoroscope", AsyncMock()) as free_hs,
        patch.object(hs, "_save_db", AsyncMock()),
        patch("app.domain.services.horoscope_service.settings") as mock_settings,
    ):
        mock_settings.force_internal_horoscopes = False
        data = await hs.get("gemini", "daily", "2026-12-13")

    assert data["source"] == "api:astroway"
    free_hs.assert_not_awaited()
