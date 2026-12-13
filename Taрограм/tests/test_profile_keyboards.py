from __future__ import annotations

from types import SimpleNamespace

from app.bot.keyboards import (
    MAIN_KB,
    ZODIAC,
    horoscope_inline,
    notify_time_inline,
    profile_inline,
    timezone_inline,
    zodiac_inline,
)


def test_main_menu_has_core_sections():
    texts = {btn.text for row in MAIN_KB.keyboard for btn in row}
    assert "♈ Мой гороскоп" in texts
    assert "👤 Профиль" in texts
    assert "🔮 Расклады Таро" in texts
    assert "🔔 Уведомления" in texts


def test_zodiac_inline_twelve_signs():
    kb = zodiac_inline()
    codes = []
    for row in kb.inline_keyboard:
        for btn in row:
            codes.append(btn.callback_data.split(":")[-1])
    assert len(codes) == 12
    assert {c for c, _ in ZODIAC} == set(codes)


def test_profile_inline_toggles_and_edits():
    user = SimpleNamespace(
        notify_daily=True,
        notify_weekly=False,
        notify_monthly=True,
        notify_hour=8,
        notify_minute=0,
    )
    kb = profile_inline(user)
    flat = [btn.callback_data for row in kb.inline_keyboard for btn in row]
    assert "toggle:daily" in flat
    assert "toggle:weekly" in flat
    assert "toggle:monthly" in flat
    assert "prof:edit:name" in flat
    assert "prof:edit:sign" in flat
    assert "prof:edit:birth" in flat
    assert "prof:edit:tz" in flat
    assert "prof:edit:time" in flat


def test_timezone_and_time_keyboards():
    tz_kb = timezone_inline()
    assert any(btn.callback_data.startswith("prof:tz:Europe/Moscow") for row in tz_kb.inline_keyboard for btn in row)
    time_kb = notify_time_inline()
    assert any(btn.callback_data == "prof:time:8" for row in time_kb.inline_keyboard for btn in row)


def test_horoscope_inline_scopes():
    kb = horoscope_inline()
    data = {btn.callback_data for row in kb.inline_keyboard for btn in row}
    assert {"hs:daily", "hs:weekly", "hs:monthly", "hs:notify"} <= data
