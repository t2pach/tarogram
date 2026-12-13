
import random, json
from datetime import datetime, timezone
from sqlalchemy import select
from app.domain.models import TarotCard, TarotDraw
from app.infra.db import SessionLocal
from app.core.config import settings

LAYOUTS = {
    "love": {"n": 3, "positions": ["Ситуация","Влияние","Совет"], "scope": "love"},
    "career": {"n": 3, "positions": ["Ресурсы","Препятствия","Потенциал"], "scope": "career"},
    "yesno": {"n": 1, "positions": ["Ответ"], "scope": "general"},
    "soul": {"n": 7, "positions": [
        "Текущее состояние","Скрытые влияния","Сила","Страхи","Кармический урок","Совет","Итог"
    ], "scope": "soul"},
}

YES_CARDS = { "Солнце", "Мир", "Император", "Туз жезлов", "Колесо Фортуны" }
NO_CARDS = { "Башня", "Дьявол", "Луна" }

async def draw(layout_type: str, seed: int | None = None) -> tuple[list[dict], str]:
    rnd = random.Random(seed)
    # Получим id карт из базы
    async with SessionLocal() as session:
        rows = (await session.execute(select(TarotCard))).scalars().all()
        if not rows:
            raise RuntimeError("Нет карт в базе. Загрузите seeds.")
        deck = list(rows)
    rnd.shuffle(deck)
    spec = LAYOUTS[layout_type]
    result = []
    for i in range(spec["n"]):
        card = deck[i]
        reversed_f = rnd.random() < settings.p_reversed
        scope = spec["scope"]
        meaning = getattr(card, f"{'reversed' if reversed_f else 'upright'}_{'general' if layout_type=='yesno' else ('love' if layout_type=='love' else ('career' if layout_type=='career' else 'soul'))}")
        result.append({
            "id": card.id, "name": card.name, "reversed": reversed_f,
            "position": spec["positions"][i], "meaning": meaning or ""
        })
    # Да/Нет логика
    answer = None
    if layout_type == "yesno":
        name = result[0]["name"]
        if name in YES_CARDS and not result[0]["reversed"]:
            answer = "Скорее ДА"
        elif name in NO_CARDS and (result[0]["reversed"] or True):
            answer = "Скорее НЕТ"
        else:
            answer = "Нейтрально / требуется уточнение"
    text_lines = [f"{i+1}) {r['position']} — {r['name']} ({'перевёрнуто' if r['reversed'] else 'прямо'}): {r['meaning']}" for i, r in enumerate(result)]
    if answer:
        text_lines.insert(0, f"Ответ: {answer}")
    return result, "\n".join(text_lines)

async def persist_draw(user_id: int, layout: str, cards: list[dict], result_text: str):
    async with SessionLocal() as session:
        obj = TarotDraw(user_id=user_id, layout=layout, cards=cards, result_text=result_text)
        session.add(obj); await session.commit()
