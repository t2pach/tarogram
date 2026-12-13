from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(settings.database_url, echo=False, pool_size=5, max_overflow=10)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


# Lightweight additive migrations for existing Postgres volumes (no Alembic yet).
_SCHEMA_MIGRATIONS = (
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS birth_date DATE",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS timezone VARCHAR DEFAULT 'Europe/Moscow'",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS notify_hour INTEGER DEFAULT 8",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS notify_minute INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ",
    "CREATE INDEX IF NOT EXISTS ix_events_name ON events (name)",
    "CREATE INDEX IF NOT EXISTS ix_events_created_at ON events (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_events_user_id ON events (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_users_last_active_at ON users (last_active_at)",
)


async def init_db() -> None:
    # Import models so metadata is populated before create_all.
    from app.domain import models as _models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in _SCHEMA_MIGRATIONS:
            # Additive only: ignore dialect quirks on fresh/dev DBs.
            try:
                await conn.execute(text(stmt))
            except Exception:
                pass


async def ping_db() -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
