from app.policy import check_policy_eligible
from datetime import datetime, timedelta, timezone


def test_eligible_within_window():
    now = datetime(2026, 9, 26, tzinfo=timezone.utc)
    order = now - timedelta(days=10)
    assert check_policy_eligible(order_date=order, now=now) is True


def test_ineligible_outside_window():
    now = datetime(2026, 9, 26, tzinfo=timezone.utc)
    order = now - timedelta(days=45)
    assert check_policy_eligible(order_date=order, now=now) is False


def test_unknown_order_date_is_eligible():
    assert check_policy_eligible(order_date=None) is True
