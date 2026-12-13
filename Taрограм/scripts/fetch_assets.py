#!/usr/bin/env python3
"""Download and optimize Rider–Waite tarot + generate zodiac/banner assets.

Tarot source: Wikimedia Commons (Rider–Waite–Smith deck, public domain).
Run from project root: python scripts/fetch_assets.py
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
TAROT_DIR = STATIC / "tarot"
ZODIAC_DIR = STATIC / "zodiac"
BANNER_DIR = STATIC / "banners"
MANIFEST = STATIC / "ASSETS_LICENSE.md"

UA = "TarogramBotAssetFetcher/1.0 (https://github.com/t2pach/tarogram; educational)"

# Card id (1..78) → Commons filename (without File: prefix)
CARD_FILES: dict[int, str] = {
    1: "RWS_Tarot_00_Fool.jpg",
    2: "RWS_Tarot_01_Magician.jpg",
    3: "RWS_Tarot_02_High_Priestess.jpg",
    4: "RWS_Tarot_03_Empress.jpg",
    5: "RWS_Tarot_04_Emperor.jpg",
    6: "RWS_Tarot_05_Hierophant.jpg",
    7: "RWS_Tarot_06_Lovers.jpg",
    8: "RWS_Tarot_07_Chariot.jpg",
    9: "RWS_Tarot_08_Strength.jpg",
    10: "RWS_Tarot_09_Hermit.jpg",
    11: "RWS_Tarot_10_Wheel_of_Fortune.jpg",
    12: "RWS_Tarot_11_Justice.jpg",
    13: "RWS_Tarot_12_Hanged_Man.jpg",
    14: "RWS_Tarot_13_Death.jpg",
    15: "RWS_Tarot_14_Temperance.jpg",
    16: "RWS_Tarot_15_Devil.jpg",
    17: "RWS_Tarot_16_Tower.jpg",
    18: "RWS_Tarot_17_Star.jpg",
    19: "RWS_Tarot_18_Moon.jpg",
    20: "RWS_Tarot_19_Sun.jpg",
    21: "RWS_Tarot_20_Judgement.jpg",
    22: "RWS_Tarot_21_World.jpg",
}
_COURT = {11: "11 (Page)", 12: "12 (Knight)", 13: "13 (Queen)", 14: "14 (King)"}


def _minor(suit: str, n: int) -> str:
    if n == 1:
        return f"RWS Tarot 1910 - {suit} 01 (Ace).png"
    if n in _COURT:
        return f"RWS Tarot 1910 - {suit} {_COURT[n]}.png"
    return f"RWS Tarot 1910 - {suit} {n:02d}.png"


for i, n in enumerate(range(1, 15), start=23):
    CARD_FILES[i] = _minor("Wands", n)
for i, n in enumerate(range(1, 15), start=37):
    CARD_FILES[i] = _minor("Cups", n)
for i, n in enumerate(range(1, 15), start=51):
    CARD_FILES[i] = _minor("Swords", n)
for i, n in enumerate(range(1, 15), start=65):
    CARD_FILES[i] = _minor("Pentacles", n)

ZODIAC = [
    ("aries", "♈", "Овен", (196, 72, 72)),
    ("taurus", "♉", "Телец", (72, 160, 96)),
    ("gemini", "♊", "Близнецы", (72, 128, 196)),
    ("cancer", "♋", "Рак", (96, 144, 180)),
    ("leo", "♌", "Лев", (212, 148, 48)),
    ("virgo", "♍", "Дева", (120, 148, 96)),
    ("libra", "♎", "Весы", (168, 120, 180)),
    ("scorpio", "♏", "Скорпион", (128, 56, 72)),
    ("sagittarius", "♐", "Стрелец", (180, 96, 48)),
    ("capricorn", "♑", "Козерог", (96, 108, 120)),
    ("aquarius", "♒", "Водолей", (64, 140, 180)),
    ("pisces", "♓", "Рыбы", (72, 112, 168)),
]

MAX_SIDE = 480
JPEG_QUALITY = 72


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def commons_url(filename: str) -> str:
    title = "File:" + filename
    api = (
        "https://commons.wikimedia.org/w/api.php?"
        + urllib.parse.urlencode(
            {
                "action": "query",
                "titles": title,
                "prop": "imageinfo",
                "iiprop": "url",
                "format": "json",
            }
        )
    )
    data = json.loads(_http_get(api).decode("utf-8"))
    pages = data["query"]["pages"]
    page = next(iter(pages.values()))
    if "imageinfo" not in page:
        raise RuntimeError(f"No imageinfo for {filename}: {page}")
    return page["imageinfo"][0]["url"]


def optimize_jpeg(raw: bytes, dest: Path) -> None:
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = img.size
    scale = min(1.0, MAX_SIDE / max(w, h))
    if scale < 1.0:
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="JPEG", quality=JPEG_QUALITY, optimize=True)


def placeholder_card(card_id: int, dest: Path, title: str) -> None:
    """Simple local fallback if Commons is unreachable."""
    img = Image.new("RGB", (300, 520), (36, 28, 48))
    draw = ImageDraw.Draw(img)
    draw.rectangle((12, 12, 287, 507), outline=(212, 175, 100), width=3)
    draw.text((40, 220), f"#{card_id}", fill=(240, 230, 200))
    draw.text((40, 260), title[:18], fill=(240, 230, 200))
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="JPEG", quality=JPEG_QUALITY, optimize=True)


def fetch_tarot() -> list[str]:
    TAROT_DIR.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for card_id, filename in CARD_FILES.items():
        out = TAROT_DIR / f"{card_id:02d}.jpg"
        if out.exists() and out.stat().st_size > 1000:
            print(f"skip {out.name}")
            continue
        try:
            url = commons_url(filename)
            print(f"GET {filename}")
            raw = _http_get(url)
            optimize_jpeg(raw, out)
            time.sleep(0.15)  # be polite to Commons
        except Exception as exc:  # noqa: BLE001
            msg = f"{card_id} {filename}: {exc}"
            print("FAIL", msg, file=sys.stderr)
            errors.append(msg)
            placeholder_card(card_id, out, filename.replace("_", " ")[:24])
    return errors


def _try_font(size: int) -> ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def generate_zodiac() -> None:
    ZODIAC_DIR.mkdir(parents=True, exist_ok=True)
    font_big = _try_font(96)
    font_small = _try_font(28)
    for code, glyph, label, color in ZODIAC:
        img = Image.new("RGB", (360, 360), (22, 20, 32))
        draw = ImageDraw.Draw(img)
        draw.ellipse((28, 28, 331, 331), outline=color, width=6)
        # Glyph may not render with default font; draw colored disc + label as reliable fallback.
        draw.ellipse((90, 70, 270, 250), fill=color)
        bbox = draw.textbbox((0, 0), glyph, font=font_big)
        gw, gh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(((360 - gw) / 2, 100 - gh / 4), glyph, fill=(255, 255, 255), font=font_big)
        lb = draw.textbbox((0, 0), label, font=font_small)
        lw = lb[2] - lb[0]
        draw.text(((360 - lw) / 2, 280), label, fill=(230, 220, 200), font=font_small)
        out = ZODIAC_DIR / f"{code}.jpg"
        img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        print(f"zodiac {out.name}")


def generate_banner() -> None:
    BANNER_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (960, 360), (18, 16, 28))
    draw = ImageDraw.Draw(img)
    for i in range(12):
        x0 = i * 80
        draw.rectangle((x0, 0, x0 + 80, 360), fill=(24 + i * 2, 20, 36 + i))
    draw.rectangle((40, 40, 919, 319), outline=(212, 175, 100), width=4)
    font = _try_font(64)
    title = "Таро-Гид"
    bbox = draw.textbbox((0, 0), title, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((960 - tw) / 2, 120), title, fill=(245, 230, 190), font=font)
    sub = _try_font(28)
    subtitle = "Гороскопы · Таро · Совместимость"
    sb = draw.textbbox((0, 0), subtitle, font=sub)
    sw = sb[2] - sb[0]
    draw.text(((960 - sw) / 2, 210), subtitle, fill=(200, 190, 170), font=sub)
    out = BANNER_DIR / "start.jpg"
    img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    print(f"banner {out.name}")


def write_license() -> None:
    MANIFEST.write_text(
        """# Источники и лицензии изображений

## Карты Таро (78)

- Колода: **Rider–Waite–Smith** (Pamela Colman Smith, 1909)
- Источник: [Wikimedia Commons — Rider-Waite tarot deck](https://commons.wikimedia.org/wiki/Category:Rider-Waite_tarot_deck)
- Лицензия: **Public Domain** (истечение срока охраны; в США колода в общественном достоянии)
- Файлы в репозитории: `app/static/tarot/01.jpg` … `78.jpg` (оптимизированные JPEG)

## Знаки зодиака (12)

- Сгенерированы локально скриптом `scripts/fetch_assets.py` (геометрия + Unicode-глифы)
- Файлы: `app/static/zodiac/{aries,…,pisces}.jpg`
- Лицензия: CC0 / Public Domain (оригинальные ассеты проекта)

## Баннер /start

- Сгенерирован локально: `app/static/banners/start.jpg`
- Лицензия: CC0 / Public Domain (оригинальный ассет проекта)

Скрипт повторной загрузки: `python scripts/fetch_assets.py`
""",
        encoding="utf-8",
    )


def main() -> int:
    print("Fetching tarot from Wikimedia Commons…")
    errors = fetch_tarot()
    print("Generating zodiac…")
    generate_zodiac()
    print("Generating banner…")
    generate_banner()
    write_license()
    total = sum(p.stat().st_size for p in STATIC.rglob("*.jpg"))
    print(f"Done. JPEG total ≈ {total / 1024 / 1024:.1f} MiB. Errors: {len(errors)}")
    return 1 if len(errors) > 10 else 0


if __name__ == "__main__":
    raise SystemExit(main())
