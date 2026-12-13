
import asyncio
from datetime import datetime, timezone
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from aiogram import Bot
from app.core.config import settings
from app.infra.db import init_db, SessionLocal
from app.domain.models import User
from app.domain.services.subscription_service import has_access
from app.domain.services.horoscope_service import get as hs_get

TZ = pytz.timezone(settings.timezone)

async def send_scope(scope: str):
    async with SessionLocal() as s:
        users = (await s.execute(select(User))).scalars().all()
    bot = Bot(token=settings.bot_token, parse_mode="HTML")
    date_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for u in users:
        if not u or not u.zodiac_sign: 
            continue
        if not has_access(u):
            continue
        # check user toggle flags
        if scope == "daily" and not u.notify_daily: 
            continue
        if scope == "weekly" and not u.notify_weekly: 
            continue
        if scope == "monthly" and not u.notify_monthly: 
            continue
        data = await hs_get(u.zodiac_sign, "daily" if scope=="daily" else "daily", date_key)
        try:
            await bot.send_message(u.telegram_id, f"♈ <b>{u.zodiac_sign.title()}</b> — {data['title']}\n{data['text']}")
        except Exception:
            pass
    await bot.session.close()

async def main():
    await init_db()
    sched = AsyncIOScheduler(timezone=TZ)
    # Ежедневно 08:00
    sched.add_job(lambda: asyncio.create_task(send_scope("daily")),
                  CronTrigger(hour=8, minute=0, timezone=TZ), id="daily")
    # Еженедельно в воскресенье 09:00
    sched.add_job(lambda: asyncio.create_task(send_scope("weekly")),
                  CronTrigger(day_of_week="sun", hour=9, minute=0, timezone=TZ), id="weekly")
    # Ежемесячно 1-го числа 10:00
    sched.add_job(lambda: asyncio.create_task(send_scope("monthly")),
                  CronTrigger(day="1", hour=10, minute=0, timezone=TZ), id="monthly")
    sched.start()
    print("Scheduler started")
    # keep running
    while True:
        await asyncio.sleep(3600)

if __name__ == "__main__":
    asyncio.run(main())
