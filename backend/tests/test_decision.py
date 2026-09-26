"""Parametrized decision-matrix tests — mocked scores, no model calls."""

import pytest

from app.decision import decide
from app.models import CustomerReason, Verdict


@pytest.mark.parametrize(
    "case_id,reason,similarity,damage,policy_eligible,expected_verdict,expected_rule",
    [
        ("T01", CustomerReason.not_liked, 0.91, 0.12, True, Verdict.auto_approved, "BENIGN_MATCH_NO_DAMAGE"),
        ("T02", CustomerReason.doesnt_fit, 0.88, 0.10, True, Verdict.auto_approved, "BENIGN_MATCH_NO_DAMAGE"),
        ("T03", CustomerReason.defective, 0.91, 0.78, True, Verdict.seller_fault, "DEFECT_MATCH_DAMAGE"),
        ("T04", CustomerReason.wrong_item, 0.32, 0.20, True, Verdict.seller_fault, "WRONG_ITEM_MISMATCH"),
        ("T05", CustomerReason.wrong_item, 0.90, 0.15, True, Verdict.needs_review, "WRONG_ITEM_MATCH"),
        ("T06", CustomerReason.defective, 0.89, 0.22, True, Verdict.needs_review, "DEFECT_NO_VISIBLE_DAMAGE"),
        ("T07", CustomerReason.not_liked, 0.28, 0.18, True, Verdict.fraud_review, "BENIGN_REASON_MISMATCH"),
        ("T08", CustomerReason.doesnt_fit, 0.25, 0.14, True, Verdict.fraud_review, "BENIGN_REASON_MISMATCH"),
        ("T09", CustomerReason.not_liked, 0.87, 0.72, True, Verdict.needs_review, "BENIGN_REASON_DAMAGE"),
        ("T10", CustomerReason.defective, 0.30, 0.80, True, Verdict.fraud_review, "DEFECT_CATALOG_MISMATCH"),
    ],
)
def test_decision_matrix(
    case_id, reason, similarity, damage, policy_eligible, expected_verdict, expected_rule
):
    result = decide(
        reason=reason,
        similarity=similarity,
        damage=damage,
        policy_eligible=policy_eligible,
        match_threshold=0.75,
        damage_threshold=0.60,
    )
    assert result.verdict == expected_verdict, f"{case_id} verdict mismatch"
    assert result.rule_id == expected_rule, f"{case_id} rule mismatch"
    assert result.explanation  # non-empty explanation required


def test_policy_ineligible_short_circuit():
    result = decide(
        reason=CustomerReason.not_liked,
        similarity=0.95,
        damage=0.05,
        policy_eligible=False,
    )
    assert result.verdict == Verdict.needs_review
    assert result.rule_id == "POLICY_INELIGIBLE"


def test_seller_fault_never_encoded_as_fraud():
    """Wrong-item mismatch is seller_fault, never fraud_review."""
    result = decide(
        reason=CustomerReason.wrong_item,
        similarity=0.20,
        damage=0.10,
        policy_eligible=True,
    )
    assert result.verdict == Verdict.seller_fault
    assert result.verdict != Verdict.fraud_review


def test_decide_accepts_string_reason():
    result = decide("defective", 0.91, 0.78, True)
    assert result.verdict == Verdict.seller_fault
    assert result.rule_id == "DEFECT_MATCH_DAMAGE"
