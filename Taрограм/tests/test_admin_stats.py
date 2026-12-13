from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.bot.keyboards import ADMIN_MENU_TEXT, MAIN_KB, main_kb
from app.core import security
from app.core.security import is_bot_admin
from app.domain.models import Base, Event, PaymentTicket, TarotDraw, User
from app.domain.services.event_service import (
    EVENT_COMPAT,
    EVENT_HOROSCOPE,
    EVENT_TAROT,
    log_event,
)
from app.domain.services.stats_service import (
    AdminStats,
    format_admin_stats_text,
    gather_admin_stats,
)


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as sess:
        yield sess
    await engine.dispose()


def test_is_bot_admin_respects_admin_ids():
    with patch.object(security.settings, "admin_ids", [111, 222]):
        assert is_bot_admin(111) is True
        assert is_bot_admin(222) is True
        assert is_bot_admin(333) is False
        assert is_bot_admin(None) is False


def test_main_kb_admin_button_only_for_admins():
    plain = {btn.text for row in MAIN_KB.keyboard for btn in row}
    assert ADMIN_MENU_TEXT not in plain

    admin = {btn.text for row in main_kb(is_admin=True).keyboard for btn in row}
    assert ADMIN_MENU_TEXT in admin
    assert "♈ Мой гороскоп" in admin


def test_format_admin_stats_text_contains_key_blocks():
    text = format_admin_stats_text(
        AdminStats(
            users_total=10,
            users_new_today=1,
            users_new_7d=3,
            users_new_30d=8,
            users_active_1d=2,
            users_active_7d=5,
            users_notify_on=4,
            zodiac_distribution=[("Овен", 3), ("Лев", 2)],
            subs_active=1,
            trials_active=2,
            usage_tarot=7,
            usage_horoscope=9,
            usage_compat=4,
            top_features_7d=[("Гороскопы", 5), ("Расклады Таро", 3)],
            tickets_pending=2,
        )
    )
    assert "Админ-статистика" in text
    assert "Всего: <b>10</b>" in text
    assert "Овен: 3" in text
    assert "Открытые «Оплатил»: 2" in text
    assert "Гороскопы: 5" in text


@pytest.mark.asyncio
async def test_gather_admin_stats_and_events(session: AsyncSession):
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    users = [
        User(
            telegram_id=1,
            name="A",
            zodiac_sign="aries",
            notify_daily=True,
            notify_weekly=False,
            notify_monthly=False,
            created_at=now - timedelta(hours=2),
            last_active_at=now - timedelta(hours=1),
            trial_end_at=now + timedelta(days=2),
        ),
        User(
            telegram_id=2,
            name="B",
            zodiac_sign="leo",
            notify_daily=False,
            notify_weekly=False,
            notify_monthly=False,
            created_at=now - timedelta(days=10),
            last_active_at=now - timedelta(days=3),
            subscription_end_at=now + timedelta(days=5),
        ),
        User(
            telegram_id=3,
            name="C",
            zodiac_sign="aries",
            notify_daily=True,
            notify_weekly=True,
            notify_monthly=True,
            created_at=now - timedelta(days=40),
            updated_at=now - timedelta(days=40),
            trial_end_at=now - timedelta(days=1),
        ),
    ]
    session.add_all(users)
    await session.flush()

    session.add(TarotDraw(user_id=users[0].id, layout="love", cards={}, result_text="x"))
    session.add(PaymentTicket(user_id=users[0].id, status="pending"))
    session.add(PaymentTicket(user_id=users[1].id, status="approved"))
    await log_event(
        session,
        name=EVENT_HOROSCOPE,
        user_id=users[0].id,
        meta={"scope": "daily"},
        touch_user=False,
    )
    await log_event(
        session,
        name=EVENT_HOROSCOPE,
        user_id=users[1].id,
        meta={"scope": "weekly"},
        touch_user=False,
    )
    await log_event(
        session,
        name=EVENT_COMPAT,
        user_id=users[0].id,
        meta={"a": "aries", "b": "leo"},
        touch_user=False,
    )
    await log_event(
        session,
        name=EVENT_TAROT,
        user_id=users[0].id,
        meta={"layout": "love"},
        touch_user=False,
    )
    await session.flush()
    await session.execute(
        update(Event).values(created_at=now - timedelta(days=1))
    )
    await session.commit()

    stats = await gather_admin_stats(session, now=now)
    assert stats.users_total == 3
    assert stats.users_new_today == 1
    assert stats.users_new_7d == 1
    assert stats.users_new_30d == 2
    assert stats.users_active_1d == 1
    assert stats.users_active_7d == 2
    assert stats.users_notify_on == 2
    assert stats.subs_active == 1
    assert stats.trials_active == 1
    assert stats.tickets_pending == 1
    assert stats.usage_tarot >= 1
    assert stats.usage_horoscope == 2
    assert stats.usage_compat == 1
    assert ("Овен", 2) in stats.zodiac_distribution
    assert stats.top_features_7d
    labels = {label for label, _ in stats.top_features_7d}
    assert "Гороскопы" in labels
