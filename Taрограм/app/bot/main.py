from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import BaseFilter, Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from app.bot.keyboards import (
    COMPAT_RE,
    MAIN_KB,
    horoscope_inline,
    pay_inline,
    profile_inline,
    tarot_inline,
    zodiac_inline,
)
from app.core.config import settings
from app.domain.models import PaymentTicket, User
from app.domain.seed_loader import seed_all
from app.domain.services.compat_service import get as comp_get
from app.domain.services.horoscope_service import date_key_for
from app.domain.services.horoscope_service import get as hs_get
from app.domain.services.subscription_service import has_access, trial_dates
from app.domain.services.tarot_service import draw as tarot_draw
from app.domain.services.tarot_service import persist_draw
from app.infra.db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app.bot")

if not settings.bot_token:
    raise RuntimeError("BOT_TOKEN is required")

bot = Bot(
    token=settings.bot_token,
    default=DefaultBotProperties(parse_mode="HTML"),
)
dp = Dispatcher()


async def _get_user_by_tg(telegram_id: int) -> User | None:
    async with SessionLocal() as session:
        return (
            await session.execute(select(User).where(User.telegram_id == telegram_id))
        ).scalar_one_or_none()


async def _format_profile(user: User) -> tuple[str, object]:
    access = "да" if has_access(user) else "нет"
    until = user.subscription_end_at.date() if user.subscription_end_at else "—"
    text = (
        f"Имя: {user.name}\n"
        f"Знак: {user.zodiac_sign}\n"
        f"Подписка активна: {access}\n"
        f"До: {until}"
    )
    return text, profile_inline(user)


class AwaitingNameFilter(BaseFilter):
    """Match free-text only while the user still needs to set a name."""

    async def __call__(self, message: Message) -> bool:
        if not message.from_user:
            return False
        user = await _get_user_by_tg(message.from_user.id)
        return bool(user and not user.name)


@dp.message(Command("start"))
async def start(m: Message):
    async with SessionLocal() as session:
        row = (
            await session.execute(select(User).where(User.telegram_id == m.from_user.id))
        ).scalar_one_or_none()
        if not row:
            row = User(telegram_id=m.from_user.id, username=m.from_user.username)
            session.add(row)
            await session.commit()
            await session.refresh(row)
        else:
            # refresh fields in this session
            await session.refresh(row)

        if row.name and row.zodiac_sign:
            await m.answer(
                f"Снова рада тебя видеть, {row.name}!",
                reply_markup=MAIN_KB,
            )
            return
        if row.name and not row.zodiac_sign:
            await m.answer(
                f"{row.name}, выбери свой знак зодиака:",
                reply_markup=zodiac_inline(),
            )
            return

    await m.answer(
        "Привет! Я — <b>Таро-Гид</b>. Дам персональный гороскоп и сделаю расклад карт.\n"
        "Как тебя зовут? (ответь одним сообщением)",
    )


@dp.message(Command("menu"))
async def menu(m: Message):
    await m.answer("Выбирай раздел:", reply_markup=MAIN_KB)


@dp.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer(
        f"Вопросы по оплате: @{settings.support_username}\nВыберите: 💳 Оплата",
        reply_markup=MAIN_KB,
    )


@dp.message(F.text == "♈ Мой гороскоп")
async def my_horoscope(m: Message):
    user = await _get_user_by_tg(m.from_user.id)
    if not user or not user.zodiac_sign:
        await m.answer("Сначала укажи имя и знак через /start")
        return
    await m.answer("Выбери тип гороскопа:", reply_markup=horoscope_inline())


@dp.message(F.text == "🔮 Расклады Таро")
async def tarot_menu(m: Message):
    await m.answer("Выбери тип расклада:", reply_markup=tarot_inline())


@dp.message(F.text == "💞 Совместимость")
async def compat_start(m: Message):
    await m.answer(
        "Пришлите два знака латиницей, например: `aries leo`",
        parse_mode=None,
    )


@dp.message(F.text == "💬 Помощь")
async def help_menu(m: Message):
    await m.answer(
        f"Для оплаты выберите тариф: 49 ₽/неделя или 99 ₽/месяц. "
        f"Вопросы по оплате: @{settings.support_username}",
        reply_markup=pay_inline(),
    )


@dp.message(F.text == "👤 Профиль")
async def profile(m: Message):
    user = await _get_user_by_tg(m.from_user.id)
    if not user:
        await m.answer("Сначала регистрация: /start")
        return
    text, markup = await _format_profile(user)
    await m.answer(text, reply_markup=markup)


@dp.message(F.text.regexp(COMPAT_RE))
async def compat_go(m: Message):
    user = await _get_user_by_tg(m.from_user.id)
    if not user or not user.zodiac_sign:
        await m.answer("Сначала укажи имя и знак через /start")
        return
    if not has_access(user):
        await m.answer(
            "🔒 Доступ только по подписке. Пробный период закончился.\n"
            "Тарифы: 49 ₽/неделя или 99 ₽/месяц.",
            reply_markup=pay_inline(),
        )
        return
    a, b = m.text.lower().split()
    data = await comp_get(a, b)
    if not data:
        await m.answer("Контент для этой пары ещё не загружен. Обратитесь к администратору.")
        return
    await m.answer(
        f"{a.title()} + {b.title()}\n"
        f"💘 Любовь: {data['love']}\n"
        f"🤝 Дружба: {data['friendship']}\n"
        f"💼 Работа: {data['work']}"
    )


@dp.message(AwaitingNameFilter(), F.text & ~F.via_bot & ~F.text.startswith("/"))
async def reg_name(m: Message):
    async with SessionLocal() as session:
        row = (
            await session.execute(select(User).where(User.telegram_id == m.from_user.id))
        ).scalar_one_or_none()
        if not row:
            await m.answer("Сначала нажми /start")
            return
        row.name = m.text[:32]
        await session.commit()
        await m.answer(
            f"Рада знакомству, {row.name}! Выбери свой знак зодиака:",
            reply_markup=zodiac_inline(),
        )


@dp.message(F.text & ~F.via_bot & ~F.text.startswith("/"))
async def fallback_text(m: Message):
    await m.answer("Выбирай раздел:", reply_markup=MAIN_KB)


@dp.callback_query(F.data.startswith("reg:sign:"))
async def reg_sign(c: CallbackQuery):
    sign = c.data.split(":")[-1]
    async with SessionLocal() as session:
        row = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if row and not row.zodiac_sign:
            row.zodiac_sign = sign
            start_at, end_at = trial_dates()
            row.trial_start_at, row.trial_end_at = start_at, end_at
            await session.commit()
            await c.message.edit_text(
                f"Отлично! Твой знак: <b>{sign.title()}</b>. "
                f"Активирован бесплатный пробный период на 5 дней (до {end_at.date()}). "
                "Открываю меню 👇"
            )
            await c.message.answer("Выбирай раздел:", reply_markup=MAIN_KB)
            return
    await c.answer("Готово!")


@dp.callback_query(F.data == "hs:notify")
async def hs_notify(c: CallbackQuery):
    user = await _get_user_by_tg(c.from_user.id)
    if not user:
        await c.answer("Сначала регистрация: /start", show_alert=True)
        return
    text, markup = await _format_profile(user)
    await c.message.answer(text, reply_markup=markup)
    await c.answer()


@dp.callback_query(F.data.startswith("hs:"))
async def hs(c: CallbackQuery):
    scope = c.data.split(":")[1]
    if scope not in {"daily", "weekly", "monthly"}:
        await c.answer()
        return
    user = await _get_user_by_tg(c.from_user.id)
    if not user:
        await c.answer("Сначала регистрация: /start", show_alert=True)
        return
    if not has_access(user):
        await c.message.edit_text(
            "🔒 Доступ только по подписке. Пробный период закончился.\n"
            "Тарифы: 49 ₽/неделя или 99 ₽/месяц."
        )
        await c.message.answer("Перейдите к оплате:", reply_markup=pay_inline())
        return

    data = await hs_get(user.zodiac_sign, scope, date_key_for(scope))
    await c.message.edit_text(
        f"♈ <b>{user.zodiac_sign.title()}</b> — {data['title']}\n{data['text']}"
    )


@dp.callback_query(F.data.startswith("tarot:"))
async def tarot(c: CallbackQuery):
    layout = c.data.split(":")[1]
    user = await _get_user_by_tg(c.from_user.id)
    if not user:
        await c.answer("Сначала регистрация: /start", show_alert=True)
        return
    if not has_access(user):
        await c.message.edit_text("🔒 Доступ только по подписке.")
        await c.message.answer("Перейдите к оплате:", reply_markup=pay_inline())
        return
    try:
        cards, text = await tarot_draw(layout)
    except RuntimeError as exc:
        await c.message.edit_text(str(exc))
        return
    await persist_draw(user.id, layout, cards, text)
    title = {
        "love": "❤️ Любовь",
        "career": "💼 Карьера",
        "yesno": "❓ Да/Нет",
        "soul": "🧭 Путь души",
    }.get(layout, layout)
    await c.message.edit_text(f"{title}\n{text}")


@dp.callback_query(F.data == "pay:info")
async def pay_info(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text(
        f"{settings.payment_details}\nПосле оплаты нажмите «Оплатил ✅»."
    )


@dp.callback_query(F.data == "pay:paid")
async def pay_paid(c: CallbackQuery):
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала регистрация: /start", show_alert=True)
            return
        session.add(PaymentTicket(user_id=user.id, status="pending"))
        await session.commit()
    await c.message.edit_text("Спасибо! Мы проверим и активируем подписку вручную.")


@dp.callback_query(F.data.startswith("toggle:"))
async def toggle_notifications(c: CallbackQuery):
    which = c.data.split(":")[1]
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала регистрация: /start", show_alert=True)
            return
        if which == "daily":
            user.notify_daily = not user.notify_daily
        elif which == "weekly":
            user.notify_weekly = not user.notify_weekly
        elif which == "monthly":
            user.notify_monthly = not user.notify_monthly
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_profile(user)
    await c.answer("Сохранено")
    await c.message.edit_text(text, reply_markup=markup)


async def main() -> None:
    await init_db()
    if settings.seed_on_startup:
        counts = await seed_all()
        logger.info("Seeded content on startup: %s", counts)
    logger.info("Starting polling…")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
