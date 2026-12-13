"""Resolve local image assets for Tarot cards, zodiac signs and banners."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
STATIC_ROOT = ROOT / "app" / "static"

TAROT_REL = "tarot/{card_id:02d}.jpg"
ZODIAC_REL = "zodiac/{sign}.jpg"
BANNER_START_REL = "banners/start.jpg"

ZODIAC_CODES = (
    "aries",
    "taurus",
    "gemini",
    "cancer",
    "leo",
    "virgo",
    "libra",
    "scorpio",
    "sagittarius",
    "capricorn",
    "aquarius",
    "pisces",
)


def static_path(*parts: str) -> Path:
    return STATIC_ROOT.joinpath(*parts)


def resolve_rel(rel: str | None) -> Path | None:
    if not rel:
        return None
    rel = str(rel).strip().lstrip("/")
    if ".." in Path(rel).parts:
        return None
    path = STATIC_ROOT / rel
    if path.is_file():
        return path
    return None


def tarot_rel(card_id: int) -> str:
    return TAROT_REL.format(card_id=int(card_id))


def tarot_path(card_id: int) -> Path | None:
    return resolve_rel(tarot_rel(card_id))


def zodiac_rel(sign: str) -> str:
    return ZODIAC_REL.format(sign=str(sign).strip().lower())


def zodiac_path(sign: str) -> Path | None:
    return resolve_rel(zodiac_rel(sign))


def banner_start_path() -> Path | None:
    return resolve_rel(BANNER_START_REL)


def rotated_jpeg_bytes(path: Path, degrees: int = 180) -> bytes:
    img = Image.open(path).convert("RGB")
    if degrees % 360:
        img = img.rotate(degrees, expand=True)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80, optimize=True)
    return buf.getvalue()


def asset_inventory() -> dict[str, int]:
    tarot = sum(1 for i in range(1, 79) if tarot_path(i))
    zodiac = sum(1 for code in ZODIAC_CODES if zodiac_path(code))
    banner = 1 if banner_start_path() else 0
    return {"tarot": tarot, "zodiac": zodiac, "banner": banner}
