"""Pure policy evaluation — no I/O. Parity with app.decision.decide()."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.decision import decide
from app.domains.models import DecisionOutcome
from app.models import Verdict

RULE_EXPLANATIONS: dict[str, str] = {
    "POLICY_INELIGIBLE": (
        "Return is outside the eligible policy window and requires human review."
    ),
    "BENIGN_MATCH_NO_DAMAGE": "Catalog match and no visible damage.",
    "BENIGN_REASON_MISMATCH": "Submitted item differs from the ordered catalog item.",
    "BENIGN_REASON_DAMAGE": "Visible damage conflicts with the selected return reason.",
    "DEFECT_MATCH_DAMAGE": "Item matches catalog and shows visible damage.",
    "DEFECT_NO_VISIBLE_DAMAGE": "Defect was claimed but is not visibly confirmed.",
    "DEFECT_CATALOG_MISMATCH": "Submitted item does not match the ordered catalog item.",
    "WRONG_ITEM_MISMATCH": "Returned item differs from the ordered catalog item.",
    "WRONG_ITEM_MATCH": "Returned item matches the catalog despite a wrong-item claim.",
    "UNKNOWN_REASON": "Unrecognized reason; routed for human review.",
}

_DEFAULT_THRESHOLDS = {
    "match_threshold": 0.75,
    "damage_threshold": 0.60,
    "min_image_quality_similarity": 0.15,
}


@dataclass(frozen=True)
class EvaluationSignals:
    customer_reason: str
    similarity: float
    damage: float
    policy_eligible: bool


@dataclass(frozen=True)
class OrderFacts:
    """Order context for future policy rules; unused by the default matrix."""

    ordered_at: str | None = None
    days_since_order: int | None = None


@dataclass(frozen=True)
class EvaluationResult:
    outcome: DecisionOutcome
    rule_ids: list[str]
    explanation: str


def _verdict_to_outcome(verdict: Verdict) -> DecisionOutcome:
    return DecisionOutcome(verdict.value)


def default_thresholds() -> dict[str, float]:
    return dict(_DEFAULT_THRESHOLDS)


def default_policy_document() -> dict[str, Any]:
    """Seed document aligned with config/thresholds.yaml defaults."""
    return {
        "engine": "decision_matrix_v1",
        "thresholds": default_thresholds(),
        "rules": {
            "default": "builtin_matrix",
            "templates": RULE_EXPLANATIONS,
        },
    }


def _resolve_thresholds(thresholds: dict[str, Any] | None) -> tuple[float, float]:
    merged = {**_DEFAULT_THRESHOLDS, **(thresholds or {})}
    return float(merged["match_threshold"]), float(merged["damage_threshold"])


def evaluate(
    signals: EvaluationSignals,
    order_facts: OrderFacts | None = None,
    policy_rules: dict[str, Any] | None = None,
    thresholds: dict[str, Any] | None = None,
) -> EvaluationResult:
    """Evaluate return signals against policy thresholds (wraps decide() for parity)."""
    _ = order_facts
    _ = policy_rules
    match_threshold, damage_threshold = _resolve_thresholds(thresholds)
    decision = decide(
        reason=signals.customer_reason,
        similarity=signals.similarity,
        damage=signals.damage,
        policy_eligible=signals.policy_eligible,
        match_threshold=match_threshold,
        damage_threshold=damage_threshold,
    )
    explanation = RULE_EXPLANATIONS.get(decision.rule_id, decision.explanation)
    return EvaluationResult(
        outcome=_verdict_to_outcome(decision.verdict),
        rule_ids=[decision.rule_id],
        explanation=explanation,
    )


def evaluation_snapshot(result: EvaluationResult) -> dict[str, Any]:
    """Stable dict for replay / snapshot tests."""
    return {
        "outcome": result.outcome.value,
        "rule_ids": list(result.rule_ids),
        "explanation": result.explanation,
    }