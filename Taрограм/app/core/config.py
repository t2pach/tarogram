
from pydantic import BaseModel
import os

class Settings(BaseModel):
    bot_token: str = os.getenv("BOT_TOKEN", "")
    admin_ids: list[int] = [int(x) for x in os.getenv("ADMIN_IDS","").split(",") if x.strip().isdigit()]
    admin_panel_token: str = os.getenv("ADMIN_PANEL_TOKEN","changeme")

    database_url: str = os.getenv("DATABASE_URL","postgresql+asyncpg://tarot:tarot@localhost:5432/tarot")
    redis_url: str = os.getenv("REDIS_URL","redis://localhost:6379/0")

    timezone: str = os.getenv("TIMEZONE","Europe/Moscow")
    force_internal_horoscopes: bool = os.getenv("FORCE_INTERNAL_HOROSCOPES","false").lower() == "true"
    p_reversed: float = float(os.getenv("P_REVERSED","0.5"))

settings = Settings()
