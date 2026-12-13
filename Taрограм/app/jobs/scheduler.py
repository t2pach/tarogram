from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import pytz
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.bot.keyboards import ZODIAC_RU
from app.core.config import settings
from app.domain.models import User
from app.domain.services.horoscope_service import date_key_for
from app.domain.services.horoscope_service import get as hs_get
from app.domain.services.subscription_service import has_access
from app.infra.db import SessionLocal, init_db
from app.infra.redis_client import cache_get, cache_set

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app.jobs.scheduler")


def _sign_label(code: str | None) -> str:
    if not code:
        return "—"
    return ZODIAC_RU.get(code, code.title())


def _user_tz(user: User):
    name = user.timezone or settings.timezone
    try:
        return pytz.timezone(name)
    except Exception:
        return pytz.timezone(settings.timezone)


def _sent_key(user_id: int, scope: str, date_key: str) -> str:
    return f"hs:sent:{user_id}:{scope}:{date_key}"


async def _already_sent(user_id: int, scope: str, date_key: str) -> bool:
    return bool(await cache_get(_sent_key(user_id, scope, date_key)))


async def _mark_sent(user_id: int, scope: str, date_key: str) -> None:
    ttl = {"daily": 36 * 3600, "weekly": 9 * 24 * 3600, "monthly": 35 * 24 * 3600}.get(
        scope, 36 * 3600
    )
    await cache_set(_sent_key(user_id, scope, date_key), "1", ttl_seconds=ttl)


def _scopes_due(local_now: datetime, user: User) -> list[str]:
    """Return scopes that should be delivered at this local minute."""
    hour = int(user.notify_hour if user.notify_hour is not None else settings.default_notify_hour)
    minute = int(user.notify_minute or 0)
    if local_now.hour != hour or local_now.minute != minute:
        return []

    due: list[str] = []
    if user.notify_daily:
        due.append("daily")
    # Monday = 0 in Python; send weekly forecast at the start of the week.
    if user.notify_weekly and local_now.weekday() == 0:
        due.append("weekly")
    if user.notify_monthly and local_now.day == 1:
        due.append("monthly")
    return due


async def tick_notifications(
    *,
    now_utc: datetime | None = None,
    bot: Any | None = None,
    users: list[User] | None = None,
) -> dict[str, int]:
    """Deliver due horoscopes.

    Injectable ``bot`` / ``users`` / ``now_utc`` keep the path unit-testable without Telegram.
    """
    stats = {"sent": 0, "skipped": 0, "blocked": 0, "errors": 0}
    owns_bot = bot is None

    if owns_bot and not settings.bot_token:
        logger.error("BOT_TOKEN missing; skip tick")
        return stats

    now_utc = now_utc or datetime.now(timezone.utc)
    if users is None:
        async with SessionLocal() as session:
            users = list((await session.execute(select(User))).scalars().all())

    if owns_bot:
        bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode="HTML"),
        )

    try:
        for user in users:
            if not user or not user.zodiac_sign:
                stats["skipped"] += 1
                continue
            if not has_access(user):
                stats["skipped"] += 1
                continue

            local_now = now_utc.astimezone(_user_tz(user))
            for scope in _scopes_due(local_now, user):
                date_key = date_key_for(scope, now_utc)
                if await _already_sent(user.id, scope, date_key):
                    stats["skipped"] += 1
                    continue
                try:
                    data = await hs_get(user.zodiac_sign, scope, date_key)
                    await bot.send_message(
                        user.telegram_id,
                        f"♈ <b>{_sign_label(user.zodiac_sign)}</b> — {data['title']}\n{data['text']}",
                    )
                    await _mark_sent(user.id, scope, date_key)
                    stats["sent"] += 1
                except TelegramForbiddenError:
                    # User blocked the bot — do not mark as sent; retry if they unblock.
                    stats["blocked"] += 1
                    logger.warning(
                        "Bot blocked by telegram_id=%s; skip %s",
                        getattr(user, "telegram_id", None),
                        scope,
                    )
                except TelegramRetryAfter as exc:
                    stats["errors"] += 1
                    logger.warning(
                        "RetryAfter %ss for telegram_id=%s scope=%s",
                        getattr(exc, "retry_after", "?"),
                        getattr(user, "telegram_id", None),
                        scope,
                    )
                except Exception:
                    stats["errors"] += 1
                    logger.exception(
                        "Failed to send %s horoscope to telegram_id=%s",
                        scope,
                        getattr(user, "telegram_id", None),
                    )
    finally:
        if owns_bot and bot is not None:
            await bot.session.close()

    if stats["sent"] or stats["blocked"] or stats["errors"]:
        logger.info("Notification tick %s at %s", stats, now_utc.isoformat())
    return stats


async def main() -> None:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required for the scheduler")
    await init_db()
    sched = AsyncIOScheduler(timezone=timezone.utc)
    # Per-user local time: check every minute instead of global fixed hours.
    sched.add_job(
        lambda: asyncio.create_task(tick_notifications()),
        CronTrigger(minute="*", timezone=timezone.utc),
        id="horoscope_tick",
        max_instances=1,
        coalesce=True,
    )
    sched.start()
    logger.info(
        "Scheduler started (per-user TZ; default_tz=%s default_hour=%s)",
        settings.timezone,
        settings.default_notify_hour,
    )
    while True:
        await asyncio.sleep(3600)


if __name__ == "__main__":
    asyncio.run(main())
