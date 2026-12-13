from __future__ import annotations

from sqlalchemy import select

from app.domain.models import CompatibilityText
from app.infra.db import SessionLocal


async def get(sign_a: str, sign_b: str) -> dict | None:
    sign_a = sign_a.strip().lower()
    sign_b = sign_b.strip().lower()
    async with SessionLocal() as session:
        row = (
            await session.execute(
                select(CompatibilityText).where(
                    CompatibilityText.sign_a == sign_a,
                    CompatibilityText.sign_b == sign_b,
                )
            )
        ).scalar_one_or_none()
        if not row:
            # Try reversed pair if only one direction was seeded.
            row = (
                await session.execute(
                    select(CompatibilityText).where(
                        CompatibilityText.sign_a == sign_b,
                        CompatibilityText.sign_b == sign_a,
                    )
                )
            ).scalar_one_or_none()
        if not row:
            return None
        return {"love": row.love, "friendship": row.friendship, "work": row.work}
