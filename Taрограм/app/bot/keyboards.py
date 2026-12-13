from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🔮 Расклады Таро"), KeyboardButton(text="♈ Мой гороскоп")],
        [KeyboardButton(text="💞 Совместимость"), KeyboardButton(text="💬 Помощь")],
        [KeyboardButton(text="👤 Профиль")],
    ],
    resize_keyboard=True,
)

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

COMPAT_RE = (
    r"^(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)"
    r"\s+"
    r"(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)$"
)


def zodiac_inline() -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for i, (code, label) in enumerate(ZODIAC, 1):
        row.append(InlineKeyboardButton(text=label, callback_data=f"reg:sign:{code}"))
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
                InlineKeyboardButton(text="📅 Ежедневный", callback_data="hs:daily"),
                InlineKeyboardButton(text="📆 Еженедельный", callback_data="hs:weekly"),
                InlineKeyboardButton(text="🗓️ Ежемесячный", callback_data="hs:monthly"),
            ],
            [InlineKeyboardButton(text="🔔 Уведомления", callback_data="hs:notify")],
        ]
    )


def pay_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💳 Реквизиты", callback_data="pay:info"),
                InlineKeyboardButton(text="✅ Оплатил", callback_data="pay:paid"),
            ]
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
        ]
    )


def profile_inline(user) -> InlineKeyboardMarkup:
    toggles = [
        [
            InlineKeyboardButton(
                text=f"🔔 Дневной: {'ВКЛ' if user.notify_daily else 'ВЫКЛ'}",
                callback_data="toggle:daily",
            )
        ],
        [
            InlineKeyboardButton(
                text=f"🔔 Недельный: {'ВКЛ' if user.notify_weekly else 'ВЫКЛ'}",
                callback_data="toggle:weekly",
            )
        ],
        [
            InlineKeyboardButton(
                text=f"🔔 Месячный: {'ВКЛ' if user.notify_monthly else 'ВЫКЛ'}",
                callback_data="toggle:monthly",
            )
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=toggles)
