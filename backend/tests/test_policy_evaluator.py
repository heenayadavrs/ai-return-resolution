"""Policy evaluator parity with decision matrix T01–T10."""

import pytest

from app.domains.models import DecisionOutcome
from app.domains.policies.evaluator import (
    EvaluationSignals,
    default_policy_document,
    evaluate,
)
from app.models import CustomerReason


@pytest.mark.parametrize(
    "case_id,reason,similarity,damage,policy_eligible,expected_outcome,expected_rule",
    [
        ("T01", CustomerReason.not_liked, 0.91, 0.12, True, DecisionOutcome.auto_approved, "BENIGN_MATCH_NO_DAMAGE"),
        ("T02", CustomerReason.doesnt_fit, 0.88, 0.10, True, DecisionOutcome.auto_approved, "BENIGN_MATCH_NO_DAMAGE"),
        ("T03", CustomerReason.defective, 0.91, 0.78, True, DecisionOutcome.seller_fault, "DEFECT_MATCH_DAMAGE"),
        ("T04", CustomerReason.wrong_item, 0.32, 0.20, True, DecisionOutcome.seller_fault, "WRONG_ITEM_MISMATCH"),
        ("T05", CustomerReason.wrong_item, 0.90, 0.15, True, DecisionOutcome.needs_review, "WRONG_ITEM_MATCH"),
        ("T06", CustomerReason.defective, 0.89, 0.22, True, DecisionOutcome.needs_review, "DEFECT_NO_VISIBLE_DAMAGE"),
        ("T07", CustomerReason.not_liked, 0.28, 0.18, True, DecisionOutcome.fraud_review, "BENIGN_REASON_MISMATCH"),
        ("T08", CustomerReason.doesnt_fit, 0.25, 0.14, True, DecisionOutcome.fraud_review, "BENIGN_REASON_MISMATCH"),
        ("T09", CustomerReason.not_liked, 0.87, 0.72, True, DecisionOutcome.needs_review, "BENIGN_REASON_DAMAGE"),
        ("T10", CustomerReason.defective, 0.30, 0.80, True, DecisionOutcome.fraud_review, "DEFECT_CATALOG_MISMATCH"),
    ],
)
def test_policy_evaluator_matrix(
    case_id,
    reason,
    similarity,
    damage,
    policy_eligible,
    expected_outcome,
    expected_rule,
):
    doc = default_policy_document()
    signals = EvaluationSignals(
        customer_reason=reason.value,
        similarity=similarity,
        damage=damage,
        policy_eligible=policy_eligible,
    )
    result = evaluate(
        signals,
        policy_rules=doc["rules"],
        thresholds=doc["thresholds"],
    )
    assert result.outcome == expected_outcome, f"{case_id} outcome mismatch"
    assert result.rule_ids == [expected_rule], f"{case_id} rule mismatch"
    assert result.explanation


def test_policy_ineligible_via_evaluator():
    doc = default_policy_document()
    signals = EvaluationSignals(
        customer_reason=CustomerReason.not_liked.value,
        similarity=0.95,
        damage=0.05,
        policy_eligible=False,
    )
    result = evaluate(signals, thresholds=doc["thresholds"])
    assert result.outcome == DecisionOutcome.needs_review
    assert result.rule_ids == ["POLICY_INELIGIBLE"]