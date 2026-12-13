from __future__ import annotations

import os

# Must be set before app.core.config is imported anywhere.
os.environ.setdefault("ADMIN_PANEL_TOKEN", "test-admin-token-32chars!!")
os.environ.setdefault("BOT_TOKEN", "000000000:TEST_TOKEN_DO_NOT_USE_LIVE")
os.environ.setdefault("FORCE_INTERNAL_HOROSCOPES", "false")
os.environ.setdefault("HOROSCOPE_LANG", "ru")
os.environ.setdefault("TIMEZONE", "Europe/Moscow")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://tarot:tarot@localhost:5432/tarot")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

from app.core.config import get_settings

get_settings.cache_clear()
