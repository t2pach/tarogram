from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Event, PaymentTicket, TarotDraw, User
from app.domain.services.event_service import (
    EVENT_COMPAT,
    EVENT_HOROSCOPE,
    EVENT_TAROT,
    FEATURE_LABELS,
)

_ZODIAC_RU = {
    "aries": "Овен",
    "taurus": "Телец",
    "gemini": "Близнецы",
    "cancer": "Рак",
    "leo": "Лев",
    "virgo": "Дева",
    "libra": "Весы",
    "scorpio": "Скорпион",
    "sagittarius": "Стрелец",
    "capricorn": "Козерог",
    "aquarius": "Водолей",
    "pisces": "Рыбы",
}


@dataclass
class AdminStats:
    users_total: int = 0
    users_new_today: int = 0
    users_new_7d: int = 0
    users_new_30d: int = 0
    users_active_1d: int = 0
    users_active_7d: int = 0
    users_notify_on: int = 0
    zodiac_distribution: list[tuple[str, int]] = field(default_factory=list)
    subs_active: int = 0
    trials_active: int = 0
    usage_tarot: int = 0
    usage_horoscope: int = 0
    usage_compat: int = 0
    top_features_7d: list[tuple[str, int]] = field(default_factory=list)
    tickets_pending: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def _aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _activity_ts():
    """Prefer last_active_at, fall back to updated_at / created_at."""
    return func.coalesce(User.last_active_at, User.updated_at, User.created_at)


async def gather_admin_stats(
    session: AsyncSession,
    *,
    now: datetime | None = None,
) -> AdminStats:
    now = _aware(now or datetime.now(timezone.utc))
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    activity = _activity_ts()

    users_total = (
        await session.execute(select(func.count()).select_from(User))
    ).scalar_one()
    users_new_today = (
        await session.execute(
            select(func.count()).select_from(User).where(User.created_at >= start_today)
        )
    ).scalar_one()
    users_new_7d = (
        await session.execute(
            select(func.count()).select_from(User).where(User.created_at >= week_ago)
        )
    ).scalar_one()
    users_new_30d = (
        await session.execute(
            select(func.count()).select_from(User).where(User.created_at >= month_ago)
        )
    ).scalar_one()
    users_active_1d = (
        await session.execute(
            select(func.count()).select_from(User).where(activity >= day_ago)
        )
    ).scalar_one()
    users_active_7d = (
        await session.execute(
            select(func.count()).select_from(User).where(activity >= week_ago)
        )
    ).scalar_one()
    users_notify_on = (
        await session.execute(
            select(func.count())
            .select_from(User)
            .where(
                or_(
                    User.notify_daily.is_(True),
                    User.notify_weekly.is_(True),
                    User.notify_monthly.is_(True),
                )
            )
        )
    ).scalar_one()

    zodiac_rows = (
        await session.execute(
            select(User.zodiac_sign, func.count())
            .where(User.zodiac_sign.is_not(None))
            .group_by(User.zodiac_sign)
            .order_by(func.count().desc())
        )
    ).all()
    zodiac_distribution = [
        (_ZODIAC_RU.get(code, code or "—"), int(count)) for code, count in zodiac_rows
    ]

    subs_active = (
        await session.execute(
            select(func.count())
            .select_from(User)
            .where(User.subscription_end_at.is_not(None), User.subscription_end_at > now)
        )
    ).scalar_one()
    trials_active = (
        await session.execute(
            select(func.count())
            .select_from(User)
            .where(User.trial_end_at.is_not(None), User.trial_end_at > now)
        )
    ).scalar_one()

    # Prefer historical tarot_draws; events cover horoscope/compat (+ tarot going forward).
    tarot_draws = (
        await session.execute(select(func.count()).select_from(TarotDraw))
    ).scalar_one()
    event_counts = dict(
        (
            await session.execute(
                select(Event.name, func.count())
                .where(Event.name.in_([EVENT_TAROT, EVENT_HOROSCOPE, EVENT_COMPAT]))
                .group_by(Event.name)
            )
        ).all()
    )
    usage_tarot = max(int(tarot_draws), int(event_counts.get(EVENT_TAROT, 0)))
    usage_horoscope = int(event_counts.get(EVENT_HOROSCOPE, 0))
    usage_compat = int(event_counts.get(EVENT_COMPAT, 0))

    top_rows = (
        await session.execute(
            select(Event.name, func.count())
            .where(
                and_(
                    Event.created_at >= week_ago,
                    Event.name.in_([EVENT_TAROT, EVENT_HOROSCOPE, EVENT_COMPAT]),
                )
            )
            .group_by(Event.name)
            .order_by(func.count().desc())
        )
    ).all()
    top_features_7d = [
        (FEATURE_LABELS.get(name, name), int(count)) for name, count in top_rows
    ]

    tickets_pending = (
        await session.execute(
            select(func.count())
            .select_from(PaymentTicket)
            .where(PaymentTicket.status == "pending")
        )
    ).scalar_one()

    return AdminStats(
        users_total=int(users_total),
        users_new_today=int(users_new_today),
        users_new_7d=int(users_new_7d),
        users_new_30d=int(users_new_30d),
        users_active_1d=int(users_active_1d),
        users_active_7d=int(users_active_7d),
        users_notify_on=int(users_notify_on),
        zodiac_distribution=zodiac_distribution,
        subs_active=int(subs_active),
        trials_active=int(trials_active),
        usage_tarot=usage_tarot,
        usage_horoscope=usage_horoscope,
        usage_compat=usage_compat,
        top_features_7d=top_features_7d,
        tickets_pending=int(tickets_pending),
    )


def format_admin_stats_text(stats: AdminStats) -> str:
    zodiac_lines = (
        "\n".join(f"• {label}: {count}" for label, count in stats.zodiac_distribution)
        or "• нет данных"
    )
    top_lines = (
        "\n".join(f"• {label}: {count}" for label, count in stats.top_features_7d)
        or "• пока нет событий"
    )
    return (
        "<b>🛠 Админ-статистика</b>\n\n"
        f"<b>Пользователи</b>\n"
        f"Всего: <b>{stats.users_total}</b>\n"
        f"Новые: сегодня {stats.users_new_today} / 7д {stats.users_new_7d} / "
        f"30д {stats.users_new_30d}\n"
        f"Активные: сутки {stats.users_active_1d} / неделя {stats.users_active_7d}\n"
        f"С уведомлениями: {stats.users_notify_on}\n\n"
        f"<b>Знаки зодиака</b>\n{zodiac_lines}\n\n"
        f"<b>Подписки</b>\n"
        f"Активные подписки: {stats.subs_active}\n"
        f"Активный триал: {stats.trials_active}\n"
        f"Открытые «Оплатил»: {stats.tickets_pending}\n\n"
        f"<b>Использование</b>\n"
        f"Таро: {stats.usage_tarot}\n"
        f"Гороскопы: {stats.usage_horoscope}\n"
        f"Совместимость: {stats.usage_compat}\n\n"
        f"<b>Топ функций за 7 дней</b>\n{top_lines}"
    )
