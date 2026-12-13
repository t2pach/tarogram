from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Event, User, utcnow

EVENT_TAROT = "tarot"
EVENT_HOROSCOPE = "horoscope"
EVENT_COMPAT = "compat"

FEATURE_LABELS = {
    EVENT_TAROT: "Расклады Таро",
    EVENT_HOROSCOPE: "Гороскопы",
    EVENT_COMPAT: "Совместимость",
}


async def log_event(
    session: AsyncSession,
    *,
    name: str,
    user_id: int | None = None,
    meta: dict | None = None,
    touch_user: bool = True,
) -> Event:
    """Append a usage event; optionally bump the user's last_active_at."""
    event = Event(user_id=user_id, name=name, meta=meta)
    session.add(event)
    if touch_user and user_id is not None:
        user = await session.get(User, user_id)
        if user is not None:
            now = utcnow()
            user.last_active_at = now
            user.updated_at = now
    return event


async def log_user_event(
    user_id: int,
    name: str,
    meta: dict | None = None,
) -> None:
    """Open a short-lived session and record one event."""
    from app.infra.db import SessionLocal

    async with SessionLocal() as session:
        await log_event(session, name=name, user_id=user_id, meta=meta)
        await session.commit()
