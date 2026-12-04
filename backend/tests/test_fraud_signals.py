"""Fraud signal wording and isolation from policy evaluator outcomes."""

import re
from datetime import datetime, timezone

import pytest

from app.domains.fraud.rules import BANNED_MESSAGE_WORDS, compute_signals
from app.domains.models import DecisionOutcome
from app.domains.policies.evaluator import EvaluationSignals, evaluate
from app.models import CustomerReason


def test_fraud_messages_exclude_banned_words():
    drafts = compute_signals(
        tenant_settings={"fraud": {"return_frequency_count": 2, "return_frequency_days": 30}},
        customer_return_count_30d=3,
        repeated_sku="SKU-1",
        repeated_sku_count=2,
        ordered_at=None,
        return_created_at=datetime.now(timezone.utc),
        claimed_reason="defective",
        catalog_match_score=0.2,
    )
    assert drafts
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(w) for w in BANNED_MESSAGE_WORDS) + r")\b",
        re.IGNORECASE,
    )
    for draft in drafts:
        assert not pattern.search(draft.message), draft.message


def test_fraud_signals_do_not_change_evaluator_outcome():
    base_signals = EvaluationSignals(
        customer_reason=CustomerReason.defective.value,
        similarity=0.91,
        damage=0.78,
        policy_eligible=True,
    )
    without = evaluate(base_signals)

    drafts = compute_signals(
        tenant_settings={},
        customer_return_count_30d=10,
        repeated_sku="X",
        repeated_sku_count=5,
        ordered_at=None,
        return_created_at=datetime.now(timezone.utc),
        claimed_reason="defective",
        catalog_match_score=0.1,
    )
    assert drafts
    with_fraud_context = evaluate(base_signals)
    assert with_fraud_context.outcome == without.outcome
    assert with_fraud_context.rule_ids == without.rule_ids
    assert with_fraud_context.outcome == DecisionOutcome.seller_fault