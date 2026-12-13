from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

load_dotenv()


class Settings(BaseModel):
    bot_token: str = Field(default_factory=lambda: os.getenv("BOT_TOKEN", "").strip())
    admin_ids: list[int] = Field(
        default_factory=lambda: [
            int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
        ]
    )
    admin_panel_token: str = Field(
        default_factory=lambda: os.getenv("ADMIN_PANEL_TOKEN", "").strip()
    )
    admin_cookie_secure: bool = Field(
        default_factory=lambda: os.getenv("ADMIN_COOKIE_SECURE", "false").lower() == "true"
    )
    admin_session_days: int = Field(
        default_factory=lambda: int(os.getenv("ADMIN_SESSION_DAYS", "7"))
    )

    database_url: str = Field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+asyncpg://tarot:tarot@localhost:5432/tarot",
        )
    )
    redis_url: str = Field(
        default_factory=lambda: os.getenv("REDIS_URL", "redis://localhost:6379/0")
    )

    timezone: str = Field(default_factory=lambda: os.getenv("TIMEZONE", "Europe/Moscow"))
    force_internal_horoscopes: bool = Field(
        default_factory=lambda: os.getenv("FORCE_INTERNAL_HOROSCOPES", "false").lower()
        == "true"
    )
    # AstroWay language (ru|en|…). FreeHoroscopeAPI fallback is English-only.
    horoscope_lang: str = Field(
        default_factory=lambda: os.getenv("HOROSCOPE_LANG", "ru").strip().lower() or "ru"
    )
    default_notify_hour: int = Field(
        default_factory=lambda: int(os.getenv("DEFAULT_NOTIFY_HOUR", "8"))
    )
    p_reversed: float = Field(
        default_factory=lambda: float(os.getenv("P_REVERSED", "0.5"))
    )
    seed_on_startup: bool = Field(
        default_factory=lambda: os.getenv("SEED_ON_STARTUP", "false").lower() == "true"
    )
    payment_details: str = Field(
        default_factory=lambda: os.getenv(
            "PAYMENT_DETAILS", "Укажите реквизиты для перевода"
        )
    )
    support_username: str = Field(
        default_factory=lambda: os.getenv("SUPPORT_USERNAME", "username").lstrip("@")
    )

    @field_validator("admin_panel_token")
    @classmethod
    def _strong_admin_token(cls, value: str) -> str:
        if not value or value.lower() in {"changeme", "secret", "password", "admin"}:
            raise ValueError(
                "ADMIN_PANEL_TOKEN must be set to a strong secret "
                "(min 16 chars, not a placeholder like changeme)"
            )
        if len(value) < 16:
            raise ValueError("ADMIN_PANEL_TOKEN must be at least 16 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
