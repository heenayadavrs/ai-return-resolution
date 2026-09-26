"""
Pure decision engine — no I/O, no model calls, no database access.
AI scores are evidence signals; this function owns the final route.
"""

from dataclasses import dataclass

from app.models import CustomerReason, Verdict


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    explanation: str
    rule_id: str


def decide(
    reason: CustomerReason | str,
    similarity: float,
    damage: float,
    policy_eligible: bool,
    match_threshold: float = 0.75,
    damage_threshold: float = 0.60,
) -> Decision:
    """
    Deterministic resolution matrix.

    policy_eligible short-circuits to needs_review (never auto-reject),
    consistent with fraud_review being human routing, not rejection.
    """
    if isinstance(reason, str):
        reason = CustomerReason(reason)

    if not policy_eligible:
        return Decision(
            verdict=Verdict.needs_review,
            explanation="Return is outside the eligible policy window and requires human review.",
            rule_id="POLICY_INELIGIBLE",
        )

    matches = similarity >= match_threshold
    damaged = damage >= damage_threshold

    if reason in {CustomerReason.not_liked, CustomerReason.doesnt_fit}:
        if matches and not damaged:
            return Decision(
                verdict=Verdict.auto_approved,
                explanation="Catalog match and no visible damage.",
                rule_id="BENIGN_MATCH_NO_DAMAGE",
            )
        if not matches:
            return Decision(
                verdict=Verdict.fraud_review,
                explanation="Submitted item differs from the ordered catalog item.",
                rule_id="BENIGN_REASON_MISMATCH",
            )
        return Decision(
            verdict=Verdict.needs_review,
            explanation="Visible damage conflicts with the selected return reason.",
            rule_id="BENIGN_REASON_DAMAGE",
        )

    if reason == CustomerReason.defective:
        if matches and damaged:
            return Decision(
                verdict=Verdict.seller_fault,
                explanation="Item matches catalog and shows visible damage.",
                rule_id="DEFECT_MATCH_DAMAGE",
            )
        if matches and not damaged:
            return Decision(
                verdict=Verdict.needs_review,
                explanation="Defect was claimed but is not visibly confirmed.",
                rule_id="DEFECT_NO_VISIBLE_DAMAGE",
            )
        return Decision(
            verdict=Verdict.fraud_review,
            explanation="Submitted item does not match the ordered catalog item.",
            rule_id="DEFECT_CATALOG_MISMATCH",
        )

    if reason == CustomerReason.wrong_item:
        if not matches:
            return Decision(
                verdict=Verdict.seller_fault,
                explanation="Returned item differs from the ordered catalog item.",
                rule_id="WRONG_ITEM_MISMATCH",
            )
        return Decision(
            verdict=Verdict.needs_review,
            explanation="Returned item matches the catalog despite a wrong-item claim.",
            rule_id="WRONG_ITEM_MATCH",
        )

    return Decision(
        verdict=Verdict.needs_review,
        explanation="Unrecognized reason; routed for human review.",
        rule_id="UNKNOWN_REASON",
    )
