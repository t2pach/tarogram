from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import pytz
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.core.config import settings
from app.domain.models import User
from app.domain.services.horoscope_service import date_key_for
from app.domain.services.horoscope_service import get as hs_get
from app.domain.services.subscription_service import has_access
from app.infra.db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app.jobs.scheduler")

TZ = pytz.timezone(settings.timezone)


async def send_scope(scope: str) -> None:
    async with SessionLocal() as session:
        users = (await session.execute(select(User))).scalars().all()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode="HTML"),
    )
    date_key = date_key_for(scope)
    try:
        for user in users:
            if not user or not user.zodiac_sign:
                continue
            if not has_access(user):
                continue
            if scope == "daily" and not user.notify_daily:
                continue
            if scope == "weekly" and not user.notify_weekly:
                continue
            if scope == "monthly" and not user.notify_monthly:
                continue
            try:
                data = await hs_get(user.zodiac_sign, scope, date_key)
                await bot.send_message(
                    user.telegram_id,
                    f"♈ <b>{user.zodiac_sign.title()}</b> — {data['title']}\n{data['text']}",
                )
            except Exception:
                logger.exception(
                    "Failed to send %s horoscope to telegram_id=%s",
                    scope,
                    getattr(user, "telegram_id", None),
                )
    finally:
        await bot.session.close()


async def main() -> None:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required for the scheduler")
    await init_db()
    sched = AsyncIOScheduler(timezone=TZ)
    sched.add_job(
        lambda: asyncio.create_task(send_scope("daily")),
        CronTrigger(hour=8, minute=0, timezone=TZ),
        id="daily",
    )
    sched.add_job(
        lambda: asyncio.create_task(send_scope("weekly")),
        CronTrigger(day_of_week="sun", hour=9, minute=0, timezone=TZ),
        id="weekly",
    )
    sched.add_job(
        lambda: asyncio.create_task(send_scope("monthly")),
        CronTrigger(day="1", hour=10, minute=0, timezone=TZ),
        id="monthly",
    )
    sched.start()
    logger.info("Scheduler started (tz=%s)", settings.timezone)
    while True:
        await asyncio.sleep(3600)


if __name__ == "__main__":
    asyncio.run(main())
