"""Snapshot replay: evaluator output must match decide() for matrix cases."""

import pytest

from app.decision import decide
from app.domains.policies.evaluator import (
    EvaluationSignals,
    evaluation_snapshot,
    evaluate,
)
from app.models import CustomerReason, Verdict

_MATRIX = [
    ("T01", CustomerReason.not_liked, 0.91, 0.12, True),
    ("T02", CustomerReason.doesnt_fit, 0.88, 0.10, True),
    ("T03", CustomerReason.defective, 0.91, 0.78, True),
    ("T04", CustomerReason.wrong_item, 0.32, 0.20, True),
    ("T05", CustomerReason.wrong_item, 0.90, 0.15, True),
    ("T06", CustomerReason.defective, 0.89, 0.22, True),
    ("T07", CustomerReason.not_liked, 0.28, 0.18, True),
    ("T08", CustomerReason.doesnt_fit, 0.25, 0.14, True),
    ("T09", CustomerReason.not_liked, 0.87, 0.72, True),
    ("T10", CustomerReason.defective, 0.30, 0.80, True),
]


@pytest.mark.parametrize("case_id,reason,sim,damage,eligible", _MATRIX)
def test_evaluator_matches_decide(case_id, reason, sim, damage, eligible):
    decision = decide(reason, sim, damage, eligible)
    signals = EvaluationSignals(
        customer_reason=reason.value,
        similarity=sim,
        damage=damage,
        policy_eligible=eligible,
    )
    ev = evaluate(signals)
    snap = evaluation_snapshot(ev)
    assert snap["outcome"] == decision.verdict.value, case_id
    assert snap["rule_ids"] == [decision.rule_id], case_id
    assert snap["explanation"] == decision.explanation, case_id


def test_policy_ineligible_replay():
    decision = decide(CustomerReason.not_liked, 0.99, 0.01, False)
    assert decision.verdict == Verdict.needs_review
    signals = EvaluationSignals("not_liked", 0.99, 0.01, False)
    snap = evaluation_snapshot(evaluate(signals))
    assert snap["rule_ids"] == [decision.rule_id]
    assert snap["outcome"] == decision.verdict.value