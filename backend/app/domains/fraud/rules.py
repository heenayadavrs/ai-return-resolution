"""Fraud signal rules — factual messaging only (no accusatory language)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

BANNED_MESSAGE_WORDS = frozenset(
    {"fraud", "scam", "abuse", "cheat", "fraudulent", "abusive", "cheater"}
)

_DEFAULT_THRESHOLDS = {
    "return_frequency_days": 30,
    "return_frequency_count": 3,
    "repeated_items_count": 2,
    "unusual_timing_hours": 24,
    "mismatched_details_min_score": 0.5,
}


@dataclass(frozen=True)
class FraudSignalDraft:
    signal_type: str
    message: str
    severity: str
    meta: dict[str, Any]


def resolve_fraud_thresholds(settings: dict[str, Any] | None) -> dict[str, Any]:
    fraud_cfg = (settings or {}).get("fraud", {})
    return {**_DEFAULT_THRESHOLDS, **fraud_cfg}


def _assert_message_safe(message: str) -> None:
    lower = message.lower()
    for word in BANNED_MESSAGE_WORDS:
        if word in lower:
            raise ValueError(f"Banned wording in fraud signal message: {word}")


def signal_return_frequency(
    *,
    return_count: int,
    window_days: int,
    thresholds: dict[str, Any],
) -> FraudSignalDraft | None:
    limit = int(thresholds["return_frequency_count"])
    days = int(thresholds["return_frequency_days"])
    if return_count < limit:
        return None
    message = f"{return_count} returns in {days} days"
    _assert_message_safe(message)
    return FraudSignalDraft(
        signal_type="return_frequency",
        message=message,
        severity="medium",
        meta={"return_count": return_count, "window_days": days},
    )


def signal_repeated_items(
    *,
    sku: str,
    repeat_count: int,
    thresholds: dict[str, Any],
) -> FraudSignalDraft | None:
    limit = int(thresholds["repeated_items_count"])
    if repeat_count < limit:
        return None
    message = f"{repeat_count} return requests for SKU {sku} in the lookback window"
    _assert_message_safe(message)
    return FraudSignalDraft(
        signal_type="repeated_items",
        message=message,
        severity="low",
        meta={"sku": sku, "repeat_count": repeat_count},
    )


def signal_unusual_timing(
    *,
    hours_between_order_and_return: float,
    thresholds: dict[str, Any],
) -> FraudSignalDraft | None:
    max_hours = float(thresholds["unusual_timing_hours"])
    if hours_between_order_and_return >= max_hours:
        return None
    message = (
        f"Return filed {hours_between_order_and_return:.1f} hours after order placement"
    )
    _assert_message_safe(message)
    return FraudSignalDraft(
        signal_type="unusual_timing",
        message=message,
        severity="low",
        meta={"hours_after_order": hours_between_order_and_return},
    )


def signal_mismatched_details(
    *,
    claimed_reason: str,
    catalog_match_score: float | None,
    thresholds: dict[str, Any],
) -> FraudSignalDraft | None:
    min_score = float(thresholds["mismatched_details_min_score"])
    if catalog_match_score is None:
        return None
    if catalog_match_score >= min_score:
        return None
    message = (
        f"Claimed reason '{claimed_reason}' with catalog match score "
        f"{catalog_match_score:.2f} below {min_score:.2f}"
    )
    _assert_message_safe(message)
    return FraudSignalDraft(
        signal_type="mismatched_details",
        message=message,
        severity="medium",
        meta={
            "claimed_reason": claimed_reason,
            "catalog_match_score": catalog_match_score,
            "threshold": min_score,
        },
    )


def compute_signals(
    *,
    tenant_settings: dict[str, Any] | None,
    customer_return_count_30d: int,
    repeated_sku: str | None,
    repeated_sku_count: int,
    ordered_at: datetime | None,
    return_created_at: datetime,
    claimed_reason: str,
    catalog_match_score: float | None,
) -> list[FraudSignalDraft]:
    thresholds = resolve_fraud_thresholds(tenant_settings)
    signals: list[FraudSignalDraft] = []

    freq = signal_return_frequency(
        return_count=customer_return_count_30d,
        window_days=int(thresholds["return_frequency_days"]),
        thresholds=thresholds,
    )
    if freq:
        signals.append(freq)

    if repeated_sku:
        rep = signal_repeated_items(
            sku=repeated_sku,
            repeat_count=repeated_sku_count,
            thresholds=thresholds,
        )
        if rep:
            signals.append(rep)

    if ordered_at is not None:
        ordered = ordered_at
        if ordered.tzinfo is None:
            ordered = ordered.replace(tzinfo=timezone.utc)
        created = return_created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        hours = (created - ordered).total_seconds() / 3600.0
        timing = signal_unusual_timing(
            hours_between_order_and_return=hours,
            thresholds=thresholds,
        )
        if timing:
            signals.append(timing)

    mismatch = signal_mismatched_details(
        claimed_reason=claimed_reason,
        catalog_match_score=catalog_match_score,
        thresholds=thresholds,
    )
    if mismatch:
        signals.append(mismatch)

    return signals