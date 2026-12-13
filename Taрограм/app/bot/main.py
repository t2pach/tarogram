
import asyncio
from datetime import datetime, timezone, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from app.core.config import settings
from app.infra.db import init_db, SessionLocal
from sqlalchemy import select, update
from app.domain.models import User, PaymentTicket
from app.domain.services.subscription_service import has_access, trial_dates, plan_delta_days
from app.domain.services.horoscope_service import get as hs_get
from app.domain.services.tarot_service import draw as tarot_draw, persist_draw
from app.domain.services.compat_service import get as comp_get
from app.bot.keyboards import MAIN_KB, zodiac_inline, horoscope_inline, tarot_inline, pay_inline, profile_inline
from aiogram.client.default import DefaultBotProperties

bot = Bot(
    token=settings.bot_token,
    default=DefaultBotProperties(parse_mode="HTML")
)

dp = Dispatcher()

@dp.message(Command("start"))
async def start(m: Message):
    # find or create
    async with SessionLocal() as s:
        row = (await s.execute(select(User).where(User.telegram_id==m.from_user.id))).scalar_one_or_none()
        if not row:
            row = User(telegram_id=m.from_user.id, username=m.from_user.username)
            s.add(row); await s.commit()
    await m.answer(
        "Привет! Я — <b>Таро-Гид</b>. Дам персональный гороскоп и сделаю расклад карт.\n"
        "Как тебя зовут? (ответь одним сообщением)",
    )

@dp.message(F.text & ~F.via_bot & ~F.text.startswith("/"))
async def reg_name(m: Message):
    async with SessionLocal() as s:
        row = (await s.execute(select(User).where(User.telegram_id==m.from_user.id))).scalar_one_or_none()
        if row and not row.name:
            row.name = m.text[:32]
            await s.commit()
            await m.answer(f"Рада знакомству, {row.name}! Выбери свой знак зодиака:", reply_markup=zodiac_inline())
            return
    # If already registered, route to menu
    await m.answer("Выбирай раздел:", reply_markup=MAIN_KB)

@dp.callback_query(F.data.startswith("reg:sign:"))
async def reg_sign(c: CallbackQuery):
    sign = c.data.split(":")[-1]
    async with SessionLocal() as s:
        row = (await s.execute(select(User).where(User.telegram_id==c.from_user.id))).scalar_one_or_none()
        if row and not row.zodiac_sign:
            row.zodiac_sign = sign
            start,end = trial_dates()
            row.trial_start_at, row.trial_end_at = start, end
            await s.commit()
            await c.message.edit_text(
                f"Отлично! Твой знак: <b>{sign.title()}</b>."
                f"Активирован бесплатный пробный период на 5 дней (до {end.date()})."
                "Открываю меню 👇"
            )
            await c.message.answer("Выбирай раздел:", reply_markup=MAIN_KB)
            return
    await c.answer("Готово!")

@dp.message(Command("menu"))
async def menu(m: Message):
    await m.answer("Выбирай раздел:", reply_markup=MAIN_KB)

@dp.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer("Вопросы по оплате: @username\nВыберите: 💳 Оплата", reply_markup=MAIN_KB)

@dp.message(F.text=="♈ Мой гороскоп")
async def my_horoscope(m: Message):
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.telegram_id==m.from_user.id))).scalar_one_or_none()
    if not user or not user.zodiac_sign:
        await m.answer("Сначала укажи имя и знак через /start")
        return
    await m.answer("Выбери тип гороскопа:", reply_markup=horoscope_inline())

@dp.callback_query(F.data.startswith("hs:"))
async def hs(c: CallbackQuery):
    scope = c.data.split(":")[1]
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.telegram_id==c.from_user.id))).scalar_one_or_none()
    if not user:
        await c.answer("Сначала регистрация: /start", show_alert=True); return

    # Access guard
    if not has_access(user):
        await c.message.edit_text(
            "🔒 Доступ только по подписке. Пробный период закончился.\nТарифы: 49 ₽/неделя или 99 ₽/месяц.",
)
        await c.message.answer("Перейдите к оплате:", reply_markup=pay_inline())
        return

    date_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    data = await hs_get(user.zodiac_sign, "daily" if scope=="daily" else "daily", date_key)
    await c.message.edit_text(
        f"♈ <b>{user.zodiac_sign.title()}</b> — {data['title']}\n{data['text']}"
    )

@dp.message(F.text=="🔮 Расклады Таро")
async def tarot_menu(m: Message):
    await m.answer("Выбери тип расклада:", reply_markup=tarot_inline())

@dp.callback_query(F.data.startswith("tarot:"))
async def tarot(c: CallbackQuery):
    layout = c.data.split(":")[1]
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.telegram_id==c.from_user.id))).scalar_one_or_none()
    if not user:
        await c.answer("Сначала регистрация: /start", show_alert=True); return
    if not has_access(user):
        await c.message.edit_text("🔒 Доступ только по подписке.")
        await c.message.answer("Перейдите к оплате:", reply_markup=pay_inline())
        return
    cards, text = await tarot_draw(layout)
    await persist_draw(user.id, layout, cards, text)
    await c.message.edit_text(
        f"{'❤️ Любовь' if layout=='love' else '💼 Карьера' if layout=='career' else '❓ Да/Нет' if layout=='yesno' else '🧭 Путь души'}\n" + text
    )

@dp.message(F.text=="💞 Совместимость")
async def compat_start(m: Message):
    await m.answer("Пришлите два знака латиницей, например: `aries leo`", parse_mode=None)

@dp.message(F.text.regexp(r"^(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)\s+(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)$"))
async def compat_go(m: Message):
    a,b = m.text.split()
    data = await comp_get(a,b)
    if not data:
        await m.answer("Контент для этой пары ещё не загружен. Обратитесь к администратору.")
        return
    await m.answer(f"{a.title()} + {b.title()}\n💘 Любовь: {data['love']}\n🤝 Дружба: {data['friendship']}\n💼 Работа: {data['work']}")

@dp.message(F.text=="💬 Помощь")
async def help_menu(m: Message):
    await m.answer("Для оплаты выберите тариф: 49 ₽/неделя или 99 ₽/месяц. Вопросы по оплате: @username", reply_markup=pay_inline())

@dp.callback_query(F.data=="pay:info")
async def pay_info(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text("Реквизиты: ... (заполните свои). После оплаты нажмите «Оплатил ✅».")

@dp.callback_query(F.data=="pay:paid")
async def pay_paid(c: CallbackQuery):
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.telegram_id==c.from_user.id))).scalar_one_or_none()
        if not user:
            await c.answer("Сначала регистрация: /start", show_alert=True); return
        ticket = PaymentTicket(user_id=user.id, status="pending")
        s.add(ticket); await s.commit()
    await c.message.edit_text("Спасибо! Мы проверим и активируем подписку вручную.")

@dp.message(F.text=="👤 Профиль")
async def profile(m: Message):
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.telegram_id==m.from_user.id))).scalar_one_or_none()
    if not user:
        await m.answer("Сначала регистрация: /start"); return
    access = "да" if has_access(user) else "нет"
    until = user.subscription_end_at.date() if user.subscription_end_at else "—"
    await m.answer(
        f"Имя: {user.name}\nЗнак: {user.zodiac_sign}\nПодписка активна: {access}\nДо: {until}",
        reply_markup=profile_inline(user)
    )

@dp.callback_query(F.data.startswith("toggle:"))
async def toggle_notifications(c: CallbackQuery):
    which = c.data.split(":")[1]
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.telegram_id==c.from_user.id))).scalar_one_or_none()
        if which=="daily": user.notify_daily = not user.notify_daily
        if which=="weekly": user.notify_weekly = not user.notify_weekly
        if which=="monthly": user.notify_monthly = not user.notify_monthly
        await s.commit()
    await c.answer("Сохранено")
    await profile(c.message)

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
