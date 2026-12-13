from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.domain import media
from app.domain.media import (
    ZODIAC_CODES,
    asset_inventory,
    banner_start_path,
    resolve_rel,
    rotated_jpeg_bytes,
    tarot_path,
    tarot_rel,
    zodiac_path,
)
from app.domain.seed_loader import _card_from_seed_row, _image_url_for


def test_tarot_assets_complete():
    inv = asset_inventory()
    assert inv["tarot"] == 78
    assert inv["zodiac"] == 12
    assert inv["banner"] == 1
    for i in range(1, 79):
        path = tarot_path(i)
        assert path is not None, f"missing tarot {i}"
        assert path.stat().st_size > 5000
        with Image.open(path) as im:
            assert im.size[0] > 100 and im.size[1] > 100


def test_zodiac_and_banner_assets():
    for code in ZODIAC_CODES:
        path = zodiac_path(code)
        assert path is not None, code
    assert banner_start_path() is not None


def test_resolve_rel_rejects_traversal():
    assert resolve_rel("../etc/passwd") is None
    assert resolve_rel(tarot_rel(1)) == tarot_path(1)


def test_rotated_jpeg_bytes():
    path = tarot_path(1)
    assert path is not None
    data = rotated_jpeg_bytes(path, 180)
    assert data[:2] == b"\xff\xd8"
    with Image.open(path) as src:
        from io import BytesIO

        with Image.open(BytesIO(data)) as rot:
            assert rot.size == src.size


def test_seed_image_url_defaults():
    assert _image_url_for({"id": 7}) == "tarot/07.jpg"
    card = _card_from_seed_row(
        {"id": 3, "name": "Жрица", "upright": "a", "reversed": "b"}
    )
    assert card.image_url == "tarot/03.jpg"


def test_assets_license_present():
    license_path = Path(media.STATIC_ROOT) / "ASSETS_LICENSE.md"
    assert license_path.is_file()
    text = license_path.read_text(encoding="utf-8")
    assert "Public Domain" in text
    assert "Rider" in text
