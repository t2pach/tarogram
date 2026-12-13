from __future__ import annotations

import csv
import json
from pathlib import Path

from sqlalchemy import delete, select

from app.domain.media import tarot_rel
from app.domain.models import CompatibilityText, TarotCard
from app.infra.db import SessionLocal

ROOT = Path(__file__).resolve().parents[2]
SEEDS = ROOT / "seeds"

SUIT_MAP = {
    None: "major",
    "": "major",
    "major": "major",
    "старший": "major",
    "жезлы": "wands",
    "wands": "wands",
    "кубки": "cups",
    "cups": "cups",
    "мечи": "swords",
    "swords": "swords",
    "пентакли": "pentacles",
    "pentacles": "pentacles",
}


def _norm_suit(raw_suit, arcana: str | None = None) -> str:
    if raw_suit is None or str(raw_suit).strip() == "":
        if arcana and str(arcana).strip().lower() in {"старший", "major"}:
            return "major"
        return "major"
    key = str(raw_suit).strip().lower()
    return SUIT_MAP.get(key, key)


def _image_url_for(row: dict) -> str | None:
    raw = (row.get("image_url") or "").strip()
    if raw:
        return raw
    try:
        return tarot_rel(int(row["id"]))
    except (KeyError, TypeError, ValueError):
        return None


def _card_from_seed_row(row: dict) -> TarotCard:
    # Compact seed format: upright/reversed (+ optional arcana/suit)
    if "upright" in row or "reversed" in row:
        upright = (row.get("upright") or "").strip()
        reversed_text = (row.get("reversed") or "").strip()
        return TarotCard(
            id=int(row["id"]),
            name=str(row["name"]).strip(),
            suit=_norm_suit(row.get("suit"), row.get("arcana")),
            upright_general=upright or None,
            upright_love=upright or None,
            upright_career=upright or None,
            upright_soul=upright or None,
            reversed_general=reversed_text or None,
            reversed_love=reversed_text or None,
            reversed_career=reversed_text or None,
            reversed_soul=reversed_text or None,
            image_url=_image_url_for(row),
        )

    # Full CSV/JSON schema matching the ORM columns
    return TarotCard(
        id=int(row["id"]),
        name=str(row["name"]).strip(),
        suit=_norm_suit(row.get("suit"), row.get("arcana")),
        upright_general=row.get("upright_general") or None,
        upright_love=row.get("upright_love") or None,
        upright_career=row.get("upright_career") or None,
        upright_soul=row.get("upright_soul") or None,
        reversed_general=row.get("reversed_general") or None,
        reversed_love=row.get("reversed_love") or None,
        reversed_career=row.get("reversed_career") or None,
        reversed_soul=row.get("reversed_soul") or None,
        image_url=_image_url_for(row),
    )


def _compat_from_row(row: dict) -> CompatibilityText:
    return CompatibilityText(
        sign_a=str(row["sign_a"]).strip().lower(),
        sign_b=str(row["sign_b"]).strip().lower(),
        love=str(row.get("love") or ""),
        friendship=str(row.get("friendship") or ""),
        work=str(row.get("work") or ""),
        version=int(row.get("version") or 1),
    )


def _load_json(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array")
    return data


def _load_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


async def load_tarot_cards(path: Path | None = None, *, replace: bool = True) -> int:
    path = path or (SEEDS / "tarot_cards_full.json")
    rows = _load_json(path) if path.suffix.lower() == ".json" else _load_csv(path)
    cards = [_card_from_seed_row(r) for r in rows]
    async with SessionLocal() as session:
        if replace:
            await session.execute(delete(TarotCard))
        for card in cards:
            existing = await session.get(TarotCard, card.id)
            if existing:
                for col in (
                    "name",
                    "suit",
                    "upright_general",
                    "upright_love",
                    "upright_career",
                    "upright_soul",
                    "reversed_general",
                    "reversed_love",
                    "reversed_career",
                    "reversed_soul",
                    "image_url",
                ):
                    setattr(existing, col, getattr(card, col))
            else:
                session.add(card)
        await session.commit()
    return len(cards)


async def load_compatibility(path: Path | None = None, *, replace: bool = True) -> int:
    path = path or (SEEDS / "compatibility_full.json")
    rows = _load_json(path) if path.suffix.lower() == ".json" else _load_csv(path)
    items = [_compat_from_row(r) for r in rows]
    async with SessionLocal() as session:
        if replace:
            await session.execute(delete(CompatibilityText))
        for item in items:
            stmt = select(CompatibilityText).where(
                CompatibilityText.sign_a == item.sign_a,
                CompatibilityText.sign_b == item.sign_b,
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if existing:
                existing.love = item.love
                existing.friendship = item.friendship
                existing.work = item.work
                existing.version = item.version
            else:
                session.add(item)
        await session.commit()
    return len(items)


async def seed_all(*, replace: bool = True) -> dict[str, int]:
    tarot = await load_tarot_cards(replace=replace)
    compat = await load_compatibility(replace=replace)
    return {"tarot_cards": tarot, "compatibility": compat}
