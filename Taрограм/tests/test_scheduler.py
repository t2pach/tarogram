from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytz

from app.jobs.scheduler import _scopes_due


def _user(**kwargs):
    base = dict(
        notify_daily=True,
        notify_weekly=True,
        notify_monthly=True,
        notify_hour=8,
        notify_minute=0,
        timezone="Europe/Moscow",
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_scopes_due_daily_only_on_match():
    tz = pytz.timezone("Europe/Moscow")
    monday_morning = tz.localize(datetime(2026, 12, 14, 8, 0))  # Monday
    user = _user()
    scopes = _scopes_due(monday_morning, user)
    assert "daily" in scopes
    assert "weekly" in scopes  # Monday
    assert "monthly" not in scopes


def test_scopes_due_wrong_minute():
    tz = pytz.timezone("Europe/Moscow")
    local = tz.localize(datetime(2026, 12, 14, 8, 1))
    assert _scopes_due(local, _user()) == []


def test_scopes_due_monthly_on_first():
    tz = pytz.timezone("Europe/Samara")
    local = tz.localize(datetime(2026, 12, 1, 9, 0))
    user = _user(notify_hour=9, timezone="Europe/Samara")
    scopes = _scopes_due(local, user)
    assert scopes == ["daily", "monthly"]


def test_scopes_respect_toggles():
    tz = pytz.timezone("Europe/Moscow")
    local = tz.localize(datetime(2026, 12, 1, 8, 0))  # Tuesday 1st
    user = _user(notify_daily=False, notify_weekly=True, notify_monthly=True)
    # Not Monday → weekly off regardless of toggle
    assert _scopes_due(local, user) == ["monthly"]
