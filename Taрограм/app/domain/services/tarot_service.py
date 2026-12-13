from __future__ import annotations

import random

from sqlalchemy import select

from app.core.config import settings
from app.domain.models import TarotCard, TarotDraw
from app.infra.db import SessionLocal

LAYOUTS = {
    "love": {"n": 3, "positions": ["Ситуация", "Влияние", "Совет"], "scope": "love"},
    "career": {
        "n": 3,
        "positions": ["Ресурсы", "Препятствия", "Потенциал"],
        "scope": "career",
    },
    "yesno": {"n": 1, "positions": ["Ответ"], "scope": "general"},
    "soul": {
        "n": 7,
        "positions": [
            "Текущее состояние",
            "Скрытые влияния",
            "Сила",
            "Страхи",
            "Кармический урок",
            "Совет",
            "Итог",
        ],
        "scope": "soul",
    },
}

YES_CARDS = {"Солнце", "Мир", "Император", "Туз жезлов", "Колесо Фортуны"}
NO_CARDS = {"Башня", "Дьявол", "Луна"}


def _meaning_for(card: TarotCard, layout_type: str, reversed_f: bool) -> str:
    orient = "reversed" if reversed_f else "upright"
    if layout_type == "yesno":
        field = f"{orient}_general"
    elif layout_type == "love":
        field = f"{orient}_love"
    elif layout_type == "career":
        field = f"{orient}_career"
    else:
        field = f"{orient}_soul"
    return getattr(card, field) or getattr(card, f"{orient}_general") or ""


def _yesno_answer(name: str, reversed_f: bool) -> str:
    if name in YES_CARDS and not reversed_f:
        return "Скорее ДА"
    if name in YES_CARDS and reversed_f:
        return "Нейтрально / требуется уточнение"
    if name in NO_CARDS and not reversed_f:
        return "Скорее НЕТ"
    if name in NO_CARDS and reversed_f:
        return "Нейтрально / требуется уточнение"
    return "Нейтрально / требуется уточнение"


async def draw(layout_type: str, seed: int | None = None) -> tuple[list[dict], str]:
    rnd = random.Random(seed)
    async with SessionLocal() as session:
        rows = (await session.execute(select(TarotCard))).scalars().all()
        if not rows:
            raise RuntimeError("Нет карт в базе. Загрузите seeds через админку «Контент».")
        deck = list(rows)

    rnd.shuffle(deck)
    spec = LAYOUTS[layout_type]
    result = []
    for i in range(spec["n"]):
        card = deck[i]
        reversed_f = rnd.random() < settings.p_reversed
        result.append(
            {
                "id": card.id,
                "name": card.name,
                "reversed": reversed_f,
                "position": spec["positions"][i],
                "meaning": _meaning_for(card, layout_type, reversed_f),
                "image_url": card.image_url,
            }
        )

    text_lines = [
        f"{i + 1}) {r['position']} — {r['name']} "
        f"({'перевёрнуто' if r['reversed'] else 'прямо'}): {r['meaning']}"
        for i, r in enumerate(result)
    ]
    if layout_type == "yesno":
        text_lines.insert(0, f"Ответ: {_yesno_answer(result[0]['name'], result[0]['reversed'])}")
    return result, "\n".join(text_lines)


async def persist_draw(user_id: int, layout: str, cards: list[dict], result_text: str) -> None:
    async with SessionLocal() as session:
        session.add(
            TarotDraw(
                user_id=user_id,
                layout=layout,
                cards=cards,
                result_text=result_text,
            )
        )
        await session.commit()
