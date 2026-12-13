from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytz
import pytest
from aiogram.exceptions import TelegramForbiddenError

from app.bot.keyboards import MAIN_KB, notifications_inline, notifications_setup_inline
from app.bot.main import _format_notifications_text
from app.jobs.scheduler import _scopes_due, tick_notifications


def _user(**kwargs):
    base = dict(
        id=1,
        telegram_id=1001,
        zodiac_sign="aries",
        name="Тест",
        timezone="Europe/Moscow",
        notify_hour=8,
        notify_minute=0,
        notify_daily=True,
        notify_weekly=True,
        notify_monthly=True,
        trial_end_at=datetime.now(timezone.utc) + timedelta(days=3),
        subscription_end_at=None,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_main_menu_has_notifications_button():
    texts = {btn.text for row in MAIN_KB.keyboard for btn in row}
    assert "🔔 Уведомления" in texts


def test_setup_and_panel_keyboards():
    setup = notifications_setup_inline()
    setup_data = {b.callback_data for row in setup.inline_keyboard for b in row}
    assert "notif:on" in setup_data
    assert "notif:edit:time" in setup_data

    user = _user(notify_daily=False, notify_weekly=True, notify_monthly=False)
    panel = notifications_inline(user)
    data = {b.callback_data for row in panel.inline_keyboard for b in row}
    assert {"notif:on", "notif:off", "notif:toggle:daily", "notif:edit:tz"} <= data


def test_notifications_status_text():
    on_user = _user()
    text = _format_notifications_text(on_user)
    assert "включены" in text
    assert "08:00" in text
    assert "Europe/Moscow" in text

    off_user = _user(notify_daily=False, notify_weekly=False, notify_monthly=False)
    assert "выключены" in _format_notifications_text(off_user)


def test_scopes_respect_enable_and_timezone_window():
    tz = pytz.timezone("Europe/Samara")
    local = tz.localize(datetime(2026, 12, 14, 9, 0))  # Monday
    user = _user(notify_hour=9, timezone="Europe/Samara")
    assert "daily" in _scopes_due(local, user)
    assert "weekly" in _scopes_due(local, user)

    user.notify_daily = False
    user.notify_weekly = False
    user.notify_monthly = False
    assert _scopes_due(local, user) == []


@pytest.mark.asyncio
async def test_tick_sends_when_enabled():
    user = _user()
    # 08:00 Moscow = 05:00 UTC in December
    now = datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
    mock_bot = AsyncMock()
    payload = {
        "title": "Aries — ежедневный гороскоп",
        "text": "Прогноз дня",
        "sign": "aries",
        "scope": "daily",
        "date_key": "2026-12-15",
        "source": "internal",
    }
    with (
        patch("app.jobs.scheduler._already_sent", AsyncMock(return_value=False)),
        patch("app.jobs.scheduler._mark_sent", AsyncMock()) as mark,
        patch("app.jobs.scheduler.hs_get", AsyncMock(return_value=payload)),
    ):
        stats = await tick_notifications(now_utc=now, bot=mock_bot, users=[user])

    assert stats["sent"] == 1
    mock_bot.send_message.assert_awaited()
    args, _kwargs = mock_bot.send_message.await_args
    assert args[0] == 1001
    assert "Прогноз дня" in args[1]
    mark.assert_awaited()


@pytest.mark.asyncio
async def test_tick_skips_when_disabled():
    user = _user(notify_daily=False, notify_weekly=False, notify_monthly=False)
    now = datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
    mock_bot = AsyncMock()
    with patch("app.jobs.scheduler.hs_get", AsyncMock()) as hs:
        stats = await tick_notifications(now_utc=now, bot=mock_bot, users=[user])
    assert stats["sent"] == 0
    mock_bot.send_message.assert_not_awaited()
    hs.assert_not_awaited()


@pytest.mark.asyncio
async def test_tick_respects_user_timezone():
    """08:00 Samara (UTC+4) is 04:00 UTC — Moscow user at 08:00 must not fire then."""
    moscow_user = _user(timezone="Europe/Moscow", notify_hour=8)
    samara_user = _user(
        id=2,
        telegram_id=2002,
        timezone="Europe/Samara",
        notify_hour=8,
    )
    now = datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)  # 08:00 Samara, 07:00 Moscow
    mock_bot = AsyncMock()
    payload = {
        "title": "t",
        "text": "ok",
        "sign": "aries",
        "scope": "daily",
        "date_key": "2026-12-15",
        "source": "internal",
    }
    with (
        patch("app.jobs.scheduler._already_sent", AsyncMock(return_value=False)),
        patch("app.jobs.scheduler._mark_sent", AsyncMock()),
        patch("app.jobs.scheduler.hs_get", AsyncMock(return_value=payload)),
    ):
        stats = await tick_notifications(
            now_utc=now, bot=mock_bot, users=[moscow_user, samara_user]
        )

    assert stats["sent"] == 1
    assert mock_bot.send_message.await_args.args[0] == 2002


@pytest.mark.asyncio
async def test_tick_blocked_user_not_marked_sent():
    user = _user()
    now = datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
    mock_bot = AsyncMock()
    mock_bot.send_message.side_effect = TelegramForbiddenError(
        method=MagicMock(spec=["__str__"]),
        message="Forbidden: bot was blocked by the user",
    )
    mark = AsyncMock()
    with (
        patch("app.jobs.scheduler._already_sent", AsyncMock(return_value=False)),
        patch("app.jobs.scheduler._mark_sent", mark),
        patch(
            "app.jobs.scheduler.hs_get",
            AsyncMock(return_value={"title": "t", "text": "x"}),
        ),
    ):
        stats = await tick_notifications(now_utc=now, bot=mock_bot, users=[user])

    assert stats["blocked"] == 1
    assert stats["sent"] == 0
    mark.assert_not_awaited()
