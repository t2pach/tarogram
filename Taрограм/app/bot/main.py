from __future__ import annotations

import asyncio
import logging
import re
from datetime import date

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import BaseFilter, Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from app.bot.keyboards import (
    ADMIN_MENU_TEXT,
    COMPAT_RE,
    ZODIAC_RU,
    horoscope_inline,
    main_kb,
    notifications_inline,
    notifications_setup_inline,
    notify_time_inline,
    pay_inline,
    profile_inline,
    tarot_inline,
    timezone_inline,
    zodiac_inline,
)
from app.bot.ui_state import clear_awaiting, get_awaiting, set_awaiting
from app.core.config import settings
from app.core.security import is_bot_admin
from app.domain.models import PaymentTicket, User, utcnow
from app.domain.seed_loader import seed_all
from app.domain.services.compat_service import get as comp_get
from app.domain.services.event_service import (
    EVENT_COMPAT,
    EVENT_HOROSCOPE,
    EVENT_TAROT,
    log_user_event,
)
from app.domain.services.horoscope_service import date_key_for
from app.domain.services.horoscope_service import get as hs_get
from app.domain.services.stats_service import format_admin_stats_text, gather_admin_stats
from app.domain.services.subscription_service import has_access, trial_dates
from app.domain.services.media_service import (
    send_start_banner,
    send_tarot_card,
    send_zodiac,
)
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

BIRTH_RE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$")
MENU_TEXTS = {
    "♈ Мой гороскоп",
    "🔮 Расклады Таро",
    "🔔 Уведомления",
    "💞 Совместимость",
    "💬 Помощь",
    "👤 Профиль",
    ADMIN_MENU_TEXT,
}


def _menu_kb(telegram_id: int | None) -> object:
    return main_kb(is_admin=is_bot_admin(telegram_id))


async def _get_user_by_tg(telegram_id: int) -> User | None:
    async with SessionLocal() as session:
        return (
            await session.execute(select(User).where(User.telegram_id == telegram_id))
        ).scalar_one_or_none()


async def _send_admin_stats(m: Message) -> None:
    if not m.from_user or not is_bot_admin(m.from_user.id):
        await m.answer("Команда только для администраторов.")
        return
    async with SessionLocal() as session:
        stats = await gather_admin_stats(session)
    await m.answer(
        format_admin_stats_text(stats),
        reply_markup=_menu_kb(m.from_user.id),
    )


def _sign_label(code: str | None) -> str:
    if not code:
        return "не выбран"
    return ZODIAC_RU.get(code, code.title())


def _notify_hour_minute(user: User) -> tuple[int, int]:
    hour = int(user.notify_hour if user.notify_hour is not None else settings.default_notify_hour)
    minute = int(user.notify_minute or 0)
    return hour, minute


def _format_notifications_text(user: User) -> str:
    hour, minute = _notify_hour_minute(user)
    tz = user.timezone or settings.timezone
    any_on = user.notify_daily or user.notify_weekly or user.notify_monthly
    status = "включены" if any_on else "выключены"
    return (
        f"<b>Уведомления</b> — сейчас <b>{status}</b>\n\n"
        f"Бот сам пришлёт гороскоп в выбранное время:\n"
        f"• дневной — {'✅ вкл' if user.notify_daily else '❌ выкл'}\n"
        f"• недельный (понедельник) — {'✅ вкл' if user.notify_weekly else '❌ выкл'}\n"
        f"• месячный (1-е число) — {'✅ вкл' if user.notify_monthly else '❌ выкл'}\n\n"
        f"Время: <b>{hour:02d}:{minute:02d}</b>\n"
        f"Часовой пояс: <b>{tz}</b>\n\n"
        "Нажми «Включить все», выбери типы или время."
    )


def _format_profile_text(user: User) -> str:
    access = "да" if has_access(user) else "нет"
    until = user.subscription_end_at.date() if user.subscription_end_at else "—"
    birth = user.birth_date.strftime("%d.%m.%Y") if user.birth_date else "не указана"
    hour, minute = _notify_hour_minute(user)
    tz = user.timezone or settings.timezone
    return (
        f"<b>Профиль</b>\n"
        f"Имя: {user.name or '—'}\n"
        f"Знак: {_sign_label(user.zodiac_sign)}\n"
        f"Дата рождения: {birth}\n"
        f"Часовой пояс: {tz}\n"
        f"Время рассылки: {hour:02d}:{minute:02d}\n"
        f"Подписка активна: {access}\n"
        f"До: {until}\n\n"
        f"Уведомления:\n"
        f"• дневной — {'вкл' if user.notify_daily else 'выкл'}\n"
        f"• недельный — {'вкл' if user.notify_weekly else 'выкл'}\n"
        f"• месячный — {'вкл' if user.notify_monthly else 'выкл'}"
    )


async def _format_profile(user: User) -> tuple[str, object]:
    return _format_profile_text(user), profile_inline(user)


async def _format_notifications(user: User) -> tuple[str, object]:
    return _format_notifications_text(user), notifications_inline(user)


async def _show_notifications(target: Message | CallbackQuery, user: User) -> None:
    text, markup = await _format_notifications(user)
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=markup)
        await target.answer()
    else:
        await target.answer(text, reply_markup=markup)


class AwaitingNameFilter(BaseFilter):
    """Match free-text only while the user still needs to set a name."""

    async def __call__(self, message: Message) -> bool:
        if not message.from_user:
            return False
        if message.text in MENU_TEXTS:
            return False
        user = await _get_user_by_tg(message.from_user.id)
        return bool(user and not user.name)


class AwaitingProfileInputFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        if not message.from_user or not message.text:
            return False
        if message.text in MENU_TEXTS or message.text.startswith("/"):
            return False
        action = await get_awaiting(message.from_user.id)
        return action in {"name", "birth"}


@dp.message(Command("start"))
async def start(m: Message):
    kb = _menu_kb(m.from_user.id)
    async with SessionLocal() as session:
        row = (
            await session.execute(select(User).where(User.telegram_id == m.from_user.id))
        ).scalar_one_or_none()
        if not row:
            now = utcnow()
            row = User(
                telegram_id=m.from_user.id,
                username=m.from_user.username,
                timezone=settings.timezone,
                notify_hour=settings.default_notify_hour,
                notify_minute=0,
                last_active_at=now,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
        else:
            row.last_active_at = utcnow()
            await session.commit()
            await session.refresh(row)

        if row.name and row.zodiac_sign:
            welcome = f"Снова рада тебя видеть, {row.name}!"
            sent = await send_start_banner(
                bot, m.chat.id, caption=welcome, reply_markup=kb
            )
            if not sent:
                await m.answer(welcome, reply_markup=kb)
            return
        if row.name and not row.zodiac_sign:
            await m.answer(
                f"{row.name}, выбери свой знак зодиака:",
                reply_markup=zodiac_inline(),
            )
            return

    intro = (
        "Привет! Я — <b>Таро-Гид</b>. Дам персональный гороскоп и сделаю расклад карт.\n"
        "Как тебя зовут? (ответь одним сообщением)"
    )
    sent = await send_start_banner(bot, m.chat.id, caption=intro)
    if not sent:
        await m.answer(intro)


@dp.message(Command("admin"))
@dp.message(F.text == ADMIN_MENU_TEXT)
async def admin_stats_cmd(m: Message):
    await _send_admin_stats(m)


@dp.message(Command("menu"))
async def menu(m: Message):
    await m.answer(
        "Главное меню — выбирай раздел:",
        reply_markup=_menu_kb(m.from_user.id),
    )


@dp.message(Command("notifications"))
@dp.message(Command("notify"))
async def notifications_cmd(m: Message):
    user = await _get_user_by_tg(m.from_user.id)
    if not user:
        await m.answer("Сначала регистрация: /start")
        return
    await _show_notifications(m, user)


@dp.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer(
        f"Вопросы по оплате: @{settings.support_username}\nВыберите: 💬 Помощь",
        reply_markup=_menu_kb(m.from_user.id),
    )


@dp.message(F.text == "🔔 Уведомления")
async def notifications_menu(m: Message):
    user = await _get_user_by_tg(m.from_user.id)
    if not user:
        await m.answer("Сначала регистрация: /start")
        return
    await _show_notifications(m, user)


@dp.message(F.text == "♈ Мой гороскоп")
async def my_horoscope(m: Message):
    user = await _get_user_by_tg(m.from_user.id)
    if not user or not user.zodiac_sign:
        await m.answer("Сначала укажи имя и знак через /start")
        return
    caption = f"Знак: <b>{_sign_label(user.zodiac_sign)}</b>\nВыбери период:"
    sent = await send_zodiac(
        bot,
        m.chat.id,
        user.zodiac_sign,
        caption=caption,
        reply_markup=horoscope_inline(),
    )
    if not sent:
        await m.answer(caption, reply_markup=horoscope_inline())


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
    if user.zodiac_sign:
        sent = await send_zodiac(
            bot,
            m.chat.id,
            user.zodiac_sign,
            caption=text[:1024],
            reply_markup=markup,
        )
        if sent:
            if len(text) > 1024:
                await m.answer(text, reply_markup=markup)
            return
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
    await log_user_event(user.id, EVENT_COMPAT, {"a": a, "b": b})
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


@dp.message(AwaitingProfileInputFilter(), F.text & ~F.via_bot)
async def profile_text_input(m: Message):
    action = await get_awaiting(m.from_user.id)
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == m.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await clear_awaiting(m.from_user.id)
            await m.answer("Сначала регистрация: /start")
            return

        if action == "name":
            user.name = m.text.strip()[:32]
            user.updated_at = utcnow()
            await session.commit()
            await session.refresh(user)
            await clear_awaiting(m.from_user.id)
            text, markup = await _format_profile(user)
            await m.answer("Имя обновлено.\n\n" + text, reply_markup=markup)
            return

        if action == "birth":
            match = BIRTH_RE.match(m.text.strip())
            if not match:
                await m.answer("Формат: ДД.ММ.ГГГГ, например 21.03.1995")
                return
            day, month, year = map(int, match.groups())
            try:
                user.birth_date = date(year, month, day)
            except ValueError:
                await m.answer("Такой даты не существует. Пример: 21.03.1995")
                return
            user.updated_at = utcnow()
            await session.commit()
            await session.refresh(user)
            await clear_awaiting(m.from_user.id)
            text, markup = await _format_profile(user)
            await m.answer("Дата рождения сохранена.\n\n" + text, reply_markup=markup)
            return


@dp.message(F.text & ~F.via_bot & ~F.text.startswith("/"))
async def fallback_text(m: Message):
    await m.answer(
        "Главное меню — выбирай раздел:",
        reply_markup=_menu_kb(m.from_user.id if m.from_user else None),
    )


@dp.callback_query(F.data == "nav:menu")
async def nav_menu(c: CallbackQuery):
    await c.answer()
    await c.message.answer(
        "Главное меню — выбирай раздел:",
        reply_markup=_menu_kb(c.from_user.id),
    )


@dp.callback_query(F.data == "prof:open")
async def prof_open(c: CallbackQuery):
    user = await _get_user_by_tg(c.from_user.id)
    if not user:
        await c.answer("Сначала /start", show_alert=True)
        return
    text, markup = await _format_profile(user)
    await c.message.edit_text(text, reply_markup=markup)
    await c.answer()


@dp.callback_query(F.data.startswith("reg:sign:"))
async def reg_sign(c: CallbackQuery):
    sign = c.data.split(":")[-1]
    async with SessionLocal() as session:
        row = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if row and not row.zodiac_sign:
            row.zodiac_sign = sign
            if not row.timezone:
                row.timezone = settings.timezone
            if row.notify_hour is None:
                row.notify_hour = settings.default_notify_hour
            start_at, end_at = trial_dates()
            row.trial_start_at, row.trial_end_at = start_at, end_at
            await session.commit()
            # Defaults: all notification types on; user confirms via setup CTA.
            row.notify_daily = True
            row.notify_weekly = True
            row.notify_monthly = True
            await session.commit()
            await c.message.edit_text(
                f"Отлично! Твой знак: <b>{_sign_label(sign)}</b>.\n"
                f"Активирован бесплатный пробный период на 5 дней (до {end_at.date()})."
            )
            await c.message.answer(
                "Хочешь, чтобы бот <b>сам присылал гороскоп</b> каждый день, "
                "раз в неделю и раз в месяц?\n\n"
                f"Сейчас: {settings.timezone}, "
                f"{settings.default_notify_hour:02d}:00 — можно сразу включить "
                "и выбрать время.",
                reply_markup=notifications_setup_inline(),
            )
            await c.message.answer(
                "Главное меню всегда здесь 👇",
                reply_markup=_menu_kb(c.from_user.id),
            )
            return
    await c.answer("Готово!")


@dp.callback_query(F.data.startswith("prof:sign:"))
async def prof_set_sign(c: CallbackQuery):
    sign = c.data.split(":")[-1]
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.zodiac_sign = sign
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_profile(user)
    await c.message.edit_text("Знак обновлён.\n\n" + text, reply_markup=markup)
    await c.answer("Сохранено")


@dp.callback_query(F.data.startswith("prof:tz:"))
async def prof_set_tz(c: CallbackQuery):
    tz = c.data[len("prof:tz:") :]
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.timezone = tz
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_profile(user)
    await c.message.edit_text("Часовой пояс обновлён.\n\n" + text, reply_markup=markup)
    await c.answer("Сохранено")


@dp.callback_query(F.data.startswith("prof:time:"))
async def prof_set_time(c: CallbackQuery):
    hour = int(c.data.split(":")[-1])
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.notify_hour = hour
        user.notify_minute = 0
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_profile(user)
    await c.message.edit_text("Время рассылки обновлено.\n\n" + text, reply_markup=markup)
    await c.answer("Сохранено")


@dp.callback_query(F.data == "notif:open")
@dp.callback_query(F.data == "hs:notify")
async def notif_open(c: CallbackQuery):
    user = await _get_user_by_tg(c.from_user.id)
    if not user:
        await c.answer("Сначала регистрация: /start", show_alert=True)
        return
    text, markup = await _format_notifications(user)
    # From horoscope menu: new message; from profile/setup: edit if possible.
    if c.data == "hs:notify":
        await c.message.answer(text, reply_markup=markup)
        await c.answer()
    else:
        await c.message.edit_text(text, reply_markup=markup)
        await c.answer()


@dp.callback_query(F.data == "notif:done")
async def notif_done(c: CallbackQuery):
    await c.answer()
    await c.message.answer(
        "Главное меню — выбирай раздел:",
        reply_markup=_menu_kb(c.from_user.id),
    )


@dp.callback_query(F.data == "notif:on")
async def notif_on(c: CallbackQuery):
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.notify_daily = True
        user.notify_weekly = True
        user.notify_monthly = True
        if user.notify_hour is None:
            user.notify_hour = settings.default_notify_hour
        if not user.timezone:
            user.timezone = settings.timezone
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_notifications(user)
    await c.message.edit_text(
        "Готово! Уведомления включены — бот будет писать сам.\n\n" + text,
        reply_markup=markup,
    )
    await c.answer("Включено")


@dp.callback_query(F.data == "notif:off")
async def notif_off(c: CallbackQuery):
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.notify_daily = False
        user.notify_weekly = False
        user.notify_monthly = False
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_notifications(user)
    await c.message.edit_text(
        "Уведомления выключены. Включить снова можно в любой момент.\n\n" + text,
        reply_markup=markup,
    )
    await c.answer("Выключено")


@dp.callback_query(F.data.startswith("notif:toggle:"))
async def notif_toggle(c: CallbackQuery):
    which = c.data.split(":")[-1]
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        if which == "daily":
            user.notify_daily = not user.notify_daily
        elif which == "weekly":
            user.notify_weekly = not user.notify_weekly
        elif which == "monthly":
            user.notify_monthly = not user.notify_monthly
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_notifications(user)
    await c.answer("Сохранено")
    await c.message.edit_text(text, reply_markup=markup)


@dp.callback_query(F.data == "notif:edit:time")
async def notif_edit_time(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text(
        "Во сколько присылать гороскоп (твоё локальное время)?",
        reply_markup=notify_time_inline(
            prefix="notif:time",
            back_callback="notif:open",
        ),
    )


@dp.callback_query(F.data == "notif:edit:tz")
async def notif_edit_tz(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text(
        "Выбери часовой пояс — по нему приходит рассылка:",
        reply_markup=timezone_inline(
            prefix="notif:tz",
            back_callback="notif:open",
        ),
    )


@dp.callback_query(F.data.startswith("notif:time:"))
async def notif_set_time(c: CallbackQuery):
    hour = int(c.data.split(":")[-1])
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.notify_hour = hour
        user.notify_minute = 0
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_notifications(user)
    await c.message.edit_text("Время сохранено.\n\n" + text, reply_markup=markup)
    await c.answer("Сохранено")


@dp.callback_query(F.data.startswith("notif:tz:"))
async def notif_set_tz(c: CallbackQuery):
    tz = c.data[len("notif:tz:") :]
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == c.from_user.id))
        ).scalar_one_or_none()
        if not user:
            await c.answer("Сначала /start", show_alert=True)
            return
        user.timezone = tz
        user.updated_at = utcnow()
        await session.commit()
        await session.refresh(user)
        text, markup = await _format_notifications(user)
    await c.message.edit_text("Часовой пояс сохранён.\n\n" + text, reply_markup=markup)
    await c.answer("Сохранено")


@dp.callback_query(F.data == "prof:edit:name")
async def prof_edit_name(c: CallbackQuery):
    await set_awaiting(c.from_user.id, "name")
    await c.answer()
    await c.message.answer("Пришли новое имя одним сообщением (до 32 символов).")


@dp.callback_query(F.data == "prof:edit:sign")
async def prof_edit_sign(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text(
        "Выбери новый знак зодиака:",
        reply_markup=zodiac_inline(prefix="prof:sign"),
    )


@dp.callback_query(F.data == "prof:edit:birth")
async def prof_edit_birth(c: CallbackQuery):
    await set_awaiting(c.from_user.id, "birth")
    await c.answer()
    await c.message.answer("Пришли дату рождения в формате ДД.ММ.ГГГГ (например 21.03.1995).")


@dp.callback_query(F.data == "prof:edit:tz")
async def prof_edit_tz(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text(
        "Выбери часовой пояс (по нему приходит рассылка):",
        reply_markup=timezone_inline(),
    )


@dp.callback_query(F.data == "prof:edit:time")
async def prof_edit_time(c: CallbackQuery):
    await c.answer()
    await c.message.edit_text(
        "Во сколько присылать гороскоп (локальное время)?",
        reply_markup=notify_time_inline(),
    )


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
    await log_user_event(user.id, EVENT_HOROSCOPE, {"scope": scope})
    text = f"♈ <b>{_sign_label(user.zodiac_sign)}</b> — {data['title']}\n{data['text']}"
    await c.message.edit_text(text)
    await send_zodiac(bot, c.message.chat.id, user.zodiac_sign)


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
    await log_user_event(user.id, EVENT_TAROT, {"layout": layout})
    title = {
        "love": "❤️ Любовь",
        "career": "💼 Карьера",
        "yesno": "❓ Да/Нет",
        "soul": "🧭 Путь души",
    }.get(layout, layout)
    await c.message.edit_text(f"{title}\n{text}")
    chat_id = c.message.chat.id
    for card in cards:
        caption = (
            f"{card['position']} — {card['name']} "
            f"({'перевёрнуто' if card['reversed'] else 'прямо'})"
        )
        await send_tarot_card(
            bot,
            chat_id,
            card["id"],
            reversed_=bool(card["reversed"]),
            caption=caption,
            image_url=card.get("image_url"),
        )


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
        user.updated_at = utcnow()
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
