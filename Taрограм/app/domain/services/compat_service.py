
from sqlalchemy import select
from app.domain.models import CompatibilityText
from app.infra.db import SessionLocal

async def get(sign_a: str, sign_b: str) -> dict | None:
    async with SessionLocal() as session:
        stmt = select(CompatibilityText).where(
            CompatibilityText.sign_a==sign_a, CompatibilityText.sign_b==sign_b
        )
        row = (await session.execute(stmt)).scalar_one_or_none()
        if not row:
            return None
        return {"love": row.love, "friendship": row.friendship, "work": row.work}
