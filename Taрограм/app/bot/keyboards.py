from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

ADMIN_MENU_TEXT = "🛠 Админ"


def main_kb(*, is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="♈ Мой гороскоп"), KeyboardButton(text="🔮 Расклады Таро")],
        [KeyboardButton(text="🔔 Уведомления"), KeyboardButton(text="👤 Профиль")],
        [KeyboardButton(text="💞 Совместимость"), KeyboardButton(text="💬 Помощь")],
    ]
    if is_admin:
        rows.append([KeyboardButton(text=ADMIN_MENU_TEXT)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


# Default menu for non-admins (and for tests that check core sections).
MAIN_KB = main_kb()

ZODIAC = [
    ("aries", "♈ Овен"),
    ("taurus", "♉ Телец"),
    ("gemini", "♊ Близнецы"),
    ("cancer", "♋ Рак"),
    ("leo", "♌ Лев"),
    ("virgo", "♍ Дева"),
    ("libra", "♎ Весы"),
    ("scorpio", "♏ Скорпион"),
    ("sagittarius", "♐ Стрелец"),
    ("capricorn", "♑ Козерог"),
    ("aquarius", "♒ Водолей"),
    ("pisces", "♓ Рыбы"),
]

ZODIAC_RU = {code: label.split(" ", 1)[1] for code, label in ZODIAC}

COMPAT_RE = (
    r"^(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)"
    r"\s+"
    r"(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)$"
)

# Common Russian Federation timezones (UTC offset label for UX).
TIMEZONES = [
    ("Europe/Kaliningrad", "Калининград UTC+2"),
    ("Europe/Moscow", "Москва UTC+3"),
    ("Europe/Samara", "Самара UTC+4"),
    ("Asia/Yekaterinburg", "Екатеринбург UTC+5"),
    ("Asia/Omsk", "Омск UTC+6"),
    ("Asia/Krasnoyarsk", "Красноярск UTC+7"),
    ("Asia/Irkutsk", "Иркутск UTC+8"),
    ("Asia/Yakutsk", "Якутск UTC+9"),
    ("Asia/Vladivostok", "Владивосток UTC+10"),
    ("Asia/Magadan", "Магадан UTC+11"),
    ("Asia/Kamchatka", "Камчатка UTC+12"),
]

NOTIFY_HOURS = (7, 8, 9, 10, 12, 18, 20, 21)


def zodiac_inline(prefix: str = "reg:sign") -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for i, (code, label) in enumerate(ZODIAC, 1):
        row.append(InlineKeyboardButton(text=label, callback_data=f"{prefix}:{code}"))
        if i % 3 == 0:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def horoscope_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📅 На сегодня", callback_data="hs:daily"),
                InlineKeyboardButton(text="📆 На неделю", callback_data="hs:weekly"),
            ],
            [
                InlineKeyboardButton(text="🗓️ На месяц", callback_data="hs:monthly"),
                InlineKeyboardButton(text="🔔 Уведомления", callback_data="hs:notify"),
            ],
            [InlineKeyboardButton(text="« В меню", callback_data="nav:menu")],
        ]
    )


def pay_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💳 Реквизиты", callback_data="pay:info"),
                InlineKeyboardButton(text="✅ Оплатил", callback_data="pay:paid"),
            ],
            [InlineKeyboardButton(text="« В меню", callback_data="nav:menu")],
        ]
    )


def tarot_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="❤️ Любовь", callback_data="tarot:love"),
                InlineKeyboardButton(text="💼 Карьера", callback_data="tarot:career"),
            ],
            [
                InlineKeyboardButton(text="❓ Да/Нет", callback_data="tarot:yesno"),
                InlineKeyboardButton(text="🧭 Путь души", callback_data="tarot:soul"),
            ],
            [InlineKeyboardButton(text="« В меню", callback_data="nav:menu")],
        ]
    )


def timezone_inline(
    prefix: str = "prof:tz",
    *,
    back_callback: str = "prof:open",
) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=label, callback_data=f"{prefix}:{tz}")]
        for tz, label in TIMEZONES
    ]
    buttons.append([InlineKeyboardButton(text="« Назад", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def notify_time_inline(
    prefix: str = "prof:time",
    *,
    back_callback: str = "prof:open",
) -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for i, hour in enumerate(NOTIFY_HOURS, 1):
        row.append(
            InlineKeyboardButton(text=f"{hour:02d}:00", callback_data=f"{prefix}:{hour}")
        )
        if i % 4 == 0:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="« Назад", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def notifications_setup_inline() -> InlineKeyboardMarkup:
    """Shown right after registration."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Включить уведомления",
                    callback_data="notif:on",
                )
            ],
            [
                InlineKeyboardButton(text="⏰ Время", callback_data="notif:edit:time"),
                InlineKeyboardButton(text="🌍 Пояс", callback_data="notif:edit:tz"),
            ],
            [InlineKeyboardButton(text="Позже — в меню", callback_data="notif:done")],
        ]
    )


def notifications_inline(user) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Включить все",
                    callback_data="notif:on",
                ),
                InlineKeyboardButton(
                    text="🔕 Выключить все",
                    callback_data="notif:off",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"🔔 День: {'вкл' if user.notify_daily else 'выкл'}",
                    callback_data="notif:toggle:daily",
                ),
                InlineKeyboardButton(
                    text=f"📆 Нед: {'вкл' if user.notify_weekly else 'выкл'}",
                    callback_data="notif:toggle:weekly",
                ),
                InlineKeyboardButton(
                    text=f"🗓️ Мес: {'вкл' if user.notify_monthly else 'выкл'}",
                    callback_data="notif:toggle:monthly",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"⏰ {int(user.notify_hour if user.notify_hour is not None else 8):02d}:"
                    f"{int(getattr(user, 'notify_minute', 0) or 0):02d}",
                    callback_data="notif:edit:time",
                ),
                InlineKeyboardButton(text="🌍 Пояс", callback_data="notif:edit:tz"),
            ],
            [InlineKeyboardButton(text="« В меню", callback_data="nav:menu")],
        ]
    )


def profile_inline(user) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔔 День: {'вкл' if user.notify_daily else 'выкл'}",
                    callback_data="toggle:daily",
                ),
                InlineKeyboardButton(
                    text=f"📆 Нед: {'вкл' if user.notify_weekly else 'выкл'}",
                    callback_data="toggle:weekly",
                ),
                InlineKeyboardButton(
                    text=f"🗓️ Мес: {'вкл' if user.notify_monthly else 'выкл'}",
                    callback_data="toggle:monthly",
                ),
            ],
            [
                InlineKeyboardButton(text="🔔 Уведомления…", callback_data="notif:open"),
            ],
            [
                InlineKeyboardButton(text="✏️ Имя", callback_data="prof:edit:name"),
                InlineKeyboardButton(text="♈ Знак", callback_data="prof:edit:sign"),
            ],
            [
                InlineKeyboardButton(text="🎂 Дата рождения", callback_data="prof:edit:birth"),
                InlineKeyboardButton(text="🌍 Часовой пояс", callback_data="prof:edit:tz"),
            ],
            [
                InlineKeyboardButton(
                    text=f"⏰ Время: {int(user.notify_hour):02d}:{int(getattr(user, 'notify_minute', 0) or 0):02d}",
                    callback_data="prof:edit:time",
                )
            ],
            [InlineKeyboardButton(text="« В меню", callback_data="nav:menu")],
        ]
    )
