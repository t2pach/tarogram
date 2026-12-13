from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def has_access(user) -> bool:
    now = datetime.now(timezone.utc)
    trial_end = _aware(getattr(user, "trial_end_at", None))
    sub_end = _aware(getattr(user, "subscription_end_at", None))
    trial_ok = trial_end is not None and trial_end > now
    sub_ok = sub_end is not None and sub_end > now
    return bool(trial_ok or sub_ok)


def trial_dates(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now, now + timedelta(days=5)


def plan_delta_days(plan: str) -> int:
    return 7 if plan == "weekly" else 30
