
from datetime import datetime, timedelta, timezone

def has_access(user) -> bool:
    now = datetime.now(timezone.utc)
    trial_ok = user.trial_end_at and user.trial_end_at > now
    sub_ok = user.subscription_end_at and user.subscription_end_at > now
    return bool(trial_ok or sub_ok)

def trial_dates(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    return now, now + timedelta(days=5)

def plan_delta_days(plan: str) -> int:
    return 7 if plan == "weekly" else 30
