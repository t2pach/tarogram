from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String)
    name: Mapped[str | None] = mapped_column(String)
    zodiac_sign: Mapped[str | None] = mapped_column(String)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # IANA timezone, e.g. Europe/Moscow. Used by the notification scheduler.
    timezone: Mapped[str] = mapped_column(String, default="Europe/Moscow")
    notify_hour: Mapped[int] = mapped_column(Integer, default=8)
    notify_minute: Mapped[int] = mapped_column(Integer, default=0)

    trial_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trial_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    subscription_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    notify_daily: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_weekly: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_monthly: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentTicket(Base):
    __tablename__ = "payment_tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String, default="pending")  # pending|approved|rejected
    plan: Mapped[str | None] = mapped_column(String)  # weekly|monthly
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HoroscopeCache(Base):
    __tablename__ = "horoscopes_cache"
    id: Mapped[int] = mapped_column(primary_key=True)
    sign: Mapped[str] = mapped_column(String)
    scope: Mapped[str] = mapped_column(String)  # daily|weekly|monthly
    date_key: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String)  # api|internal
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompatibilityText(Base):
    __tablename__ = "compatibility_texts"
    id: Mapped[int] = mapped_column(primary_key=True)
    sign_a: Mapped[str] = mapped_column(String)
    sign_b: Mapped[str] = mapped_column(String)
    love: Mapped[str] = mapped_column(Text)
    friendship: Mapped[str] = mapped_column(Text)
    work: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)


class TarotCard(Base):
    __tablename__ = "tarot_cards"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    suit: Mapped[str] = mapped_column(String)  # major|wands|cups|swords|pentacles
    upright_general: Mapped[str | None] = mapped_column(Text)
    upright_love: Mapped[str | None] = mapped_column(Text)
    upright_career: Mapped[str | None] = mapped_column(Text)
    upright_soul: Mapped[str | None] = mapped_column(Text)
    reversed_general: Mapped[str | None] = mapped_column(Text)
    reversed_love: Mapped[str | None] = mapped_column(Text)
    reversed_career: Mapped[str | None] = mapped_column(Text)
    reversed_soul: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)


class TarotDraw(Base):
    __tablename__ = "tarot_draws"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    layout: Mapped[str] = mapped_column(String)  # love|career|yesno|soul
    cards: Mapped[dict] = mapped_column(JSON)
    result_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Event(Base):
    """Lightweight usage / activity log for admin stats."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    name: Mapped[str] = mapped_column(String, nullable=False)  # tarot|horoscope|compat|…
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
