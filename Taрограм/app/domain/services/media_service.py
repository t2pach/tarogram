"""Send images via aiogram with Redis file_id cache and text fallback."""
from __future__ import annotations

import logging
from pathlib import Path

from aiogram import Bot
from aiogram.types import BufferedInputFile, FSInputFile, Message

from app.domain import media as media_paths
from app.infra.redis_client import cache_get, cache_set

logger = logging.getLogger("app.media")

FILE_ID_TTL = 60 * 60 * 24 * 30  # 30 days


def _cache_key(kind: str, key: str, *, reversed_: bool = False) -> str:
    orient = "rev" if reversed_ else "up"
    return f"tg:file_id:{kind}:{key}:{orient}"


async def _cached_file_id(kind: str, key: str, *, reversed_: bool = False) -> str | None:
    return await cache_get(_cache_key(kind, key, reversed_=reversed_))


async def _store_file_id(
    kind: str, key: str, file_id: str, *, reversed_: bool = False
) -> None:
    await cache_set(_cache_key(kind, key, reversed_=reversed_), file_id, FILE_ID_TTL)


def _input_for_path(path: Path, *, reversed_: bool, filename: str):
    if reversed_:
        data = media_paths.rotated_jpeg_bytes(path, 180)
        return BufferedInputFile(data, filename=filename)
    return FSInputFile(path)


async def send_local_photo(
    bot: Bot,
    chat_id: int,
    path: Path | None,
    *,
    kind: str,
    cache_key: str,
    caption: str | None = None,
    reversed_: bool = False,
    reply_markup=None,
) -> Message | None:
    """Send a photo from disk (or cached Telegram file_id). Returns None on failure."""
    if path is None or not path.is_file():
        return None

    cached = await _cached_file_id(kind, cache_key, reversed_=reversed_)
    try:
        if cached:
            msg = await bot.send_photo(
                chat_id,
                photo=cached,
                caption=caption,
                reply_markup=reply_markup,
            )
            return msg

        photo = _input_for_path(
            path, reversed_=reversed_, filename=f"{cache_key}{'_rev' if reversed_ else ''}.jpg"
        )
        msg = await bot.send_photo(
            chat_id,
            photo=photo,
            caption=caption,
            reply_markup=reply_markup,
        )
        file_id = msg.photo[-1].file_id if msg.photo else None
        if file_id:
            await _store_file_id(kind, cache_key, file_id, reversed_=reversed_)
        return msg
    except Exception:
        logger.exception("Failed to send photo %s/%s (rev=%s)", kind, cache_key, reversed_)
        return None


async def send_tarot_card(
    bot: Bot,
    chat_id: int,
    card_id: int,
    *,
    reversed_: bool = False,
    caption: str | None = None,
    image_url: str | None = None,
) -> Message | None:
    path = media_paths.resolve_rel(image_url) or media_paths.tarot_path(card_id)
    return await send_local_photo(
        bot,
        chat_id,
        path,
        kind="tarot",
        cache_key=str(int(card_id)),
        caption=caption,
        reversed_=reversed_,
    )


async def send_zodiac(
    bot: Bot,
    chat_id: int,
    sign: str,
    *,
    caption: str | None = None,
    reply_markup=None,
) -> Message | None:
    code = str(sign).strip().lower()
    return await send_local_photo(
        bot,
        chat_id,
        media_paths.zodiac_path(code),
        kind="zodiac",
        cache_key=code,
        caption=caption,
        reply_markup=reply_markup,
    )


async def send_start_banner(
    bot: Bot,
    chat_id: int,
    *,
    caption: str | None = None,
    reply_markup=None,
) -> Message | None:
    return await send_local_photo(
        bot,
        chat_id,
        media_paths.banner_start_path(),
        kind="banner",
        cache_key="start",
        caption=caption,
        reply_markup=reply_markup,
    )


async def answer_with_photo_or_text(
    message: Message,
    text: str,
    *,
    path: Path | None = None,
    kind: str = "misc",
    cache_key: str = "x",
    reversed_: bool = False,
    reply_markup=None,
) -> Message:
    """Prefer photo+caption; fall back to plain text if the file is missing/fails."""
    if path and path.is_file():
        msg = await send_local_photo(
            message.bot,
            message.chat.id,
            path,
            kind=kind,
            cache_key=cache_key,
            caption=text[:1024] if text else None,
            reversed_=reversed_,
            reply_markup=reply_markup,
        )
        if msg:
            if text and len(text) > 1024:
                await message.answer(text)
            return msg
    return await message.answer(text, reply_markup=reply_markup)
