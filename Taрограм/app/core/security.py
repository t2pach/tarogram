from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Optional

from app.core.config import settings

SESSION_COOKIE = "admin_session"


def is_bot_admin(telegram_id: int | None) -> bool:
    """True if telegram_id is listed in ADMIN_IDS."""
    if telegram_id is None:
        return False
    return int(telegram_id) in settings.admin_ids
CSRF_COOKIE = "csrf_token"
CSRF_FORM_FIELD = "csrf_token"


def _sign(payload: str) -> str:
    return hmac.new(
        settings.admin_panel_token.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_session_value(now: Optional[int] = None) -> str:
    ts = str(now if now is not None else int(time.time()))
    return f"{ts}.{_sign(f'session:{ts}')}"


def verify_session_value(value: str | None) -> bool:
    if not value or "." not in value:
        return False
    ts, sig = value.split(".", 1)
    if not ts.isdigit():
        return False
    age = int(time.time()) - int(ts)
    if age < 0 or age > settings.admin_session_days * 86400:
        return False
    expected = _sign(f"session:{ts}")
    return hmac.compare_digest(sig, expected)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf(cookie_token: str | None, form_token: str | None) -> bool:
    if not cookie_token or not form_token:
        return False
    return hmac.compare_digest(cookie_token, form_token)


def cookie_kwargs() -> dict:
    return {
        "httponly": True,
        "samesite": "lax",
        "secure": settings.admin_cookie_secure,
        "max_age": settings.admin_session_days * 86400,
        "path": "/",
    }
