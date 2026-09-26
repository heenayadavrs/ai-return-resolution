"""Return-policy eligibility checks. Deterministic, no AI."""

from datetime import datetime, timedelta, timezone


def check_policy_eligible(
    *,
    order_date: datetime | None = None,
    window_days: int = 30,
    now: datetime | None = None,
) -> bool:
    """
    MVP policy: returns are eligible within `window_days` of order_date.
    If order_date is unknown, treat as eligible (demo-friendly).
    """
    if order_date is None:
        return True
    current = now or datetime.now(timezone.utc)
    if order_date.tzinfo is None:
        order_date = order_date.replace(tzinfo=timezone.utc)
    return current - order_date <= timedelta(days=window_days)
