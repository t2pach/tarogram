
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import text
from app.core.config import settings

engine = create_async_engine(settings.database_url, echo=False, pool_size=5, max_overflow=10)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def init_db():
    # Minimal auto-migrate for MVP: create tables if not exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def ping_db():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
