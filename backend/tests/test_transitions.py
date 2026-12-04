"""Return case status transition table tests."""

from __future__ import annotations

import itertools

import pytest

from app.core.errors import AppError
from app.core.permissions import Role
from app.domains.models import ReturnCaseStatus as CaseStatus
from app.domains.returns.transitions import (
    TRANSITIONS,
    assert_can_transition,
    can_transition,
    get_allowed_targets,
)

LEGAL: set[tuple[CaseStatus, CaseStatus, Role | None, bool]] = {
    (CaseStatus.submitted, CaseStatus.analyzing, Role.customer, False),
    (CaseStatus.submitted, CaseStatus.analyzing, Role.reviewer, False),
    (CaseStatus.submitted, CaseStatus.analyzing, Role.admin, False),
    (CaseStatus.analyzing, CaseStatus.approved, None, True),
    (CaseStatus.analyzing, CaseStatus.pending_review, None, True),
    (CaseStatus.pending_review, CaseStatus.approved, Role.reviewer, False),
    (CaseStatus.pending_review, CaseStatus.approved, Role.admin, False),
    (CaseStatus.pending_review, CaseStatus.rejected, Role.reviewer, False),
    (CaseStatus.pending_review, CaseStatus.rejected, Role.admin, False),
    (CaseStatus.approved, CaseStatus.refunded, Role.admin, False),
}


@pytest.mark.parametrize(
    "from_status,to_status,role,system",
    [
        (CaseStatus.submitted, CaseStatus.analyzing, Role.customer, False),
        (CaseStatus.submitted, CaseStatus.analyzing, Role.reviewer, False),
        (CaseStatus.submitted, CaseStatus.analyzing, Role.admin, False),
        (CaseStatus.analyzing, CaseStatus.approved, Role.admin, True),
        (CaseStatus.analyzing, CaseStatus.pending_review, Role.reviewer, True),
        (CaseStatus.pending_review, CaseStatus.approved, Role.reviewer, False),
        (CaseStatus.pending_review, CaseStatus.rejected, Role.admin, False),
        (CaseStatus.approved, CaseStatus.refunded, Role.admin, False),
    ],
)
def test_legal_transitions(
    from_status: CaseStatus,
    to_status: CaseStatus,
    role: Role,
    system: bool,
) -> None:
    assert can_transition(from_status, to_status, role, system=system)
    assert_can_transition(from_status, to_status, role, system=system)


@pytest.mark.parametrize(
    "from_status,to_status",
    list(
        {
            pair
            for pair in itertools.product(CaseStatus, CaseStatus)
            if pair[0] != pair[1]
        }
        - {(f, t) for f, t, _r, _s in LEGAL}
    ),
)
def test_illegal_transitions_rejected_for_customer(
    from_status: CaseStatus,
    to_status: CaseStatus,
) -> None:
    assert not can_transition(from_status, to_status, Role.customer, system=False)


@pytest.mark.parametrize(
    "from_status,to_status,role",
    [
        (CaseStatus.analyzing, CaseStatus.approved, Role.admin),
        (CaseStatus.analyzing, CaseStatus.pending_review, Role.reviewer),
        (CaseStatus.submitted, CaseStatus.approved, Role.admin),
        (CaseStatus.submitted, CaseStatus.analyzing, Role.customer),
    ],
)
def test_system_only_or_disallowed_without_system(
    from_status: CaseStatus,
    to_status: CaseStatus,
    role: Role,
) -> None:
    legal_as_system = (from_status, to_status, None, True) in {
        (f, t, r, s) for f, t, r, s in LEGAL
    }
    if legal_as_system and from_status == CaseStatus.analyzing:
        assert not can_transition(from_status, to_status, role, system=False)
        with pytest.raises(AppError):
            assert_can_transition(from_status, to_status, role, system=False)
    elif (from_status, to_status, role, False) not in LEGAL:
        assert not can_transition(from_status, to_status, role, system=False)


def test_reviewer_cannot_refund_without_permission() -> None:
    assert not can_transition(
        CaseStatus.approved,
        CaseStatus.refunded,
        Role.reviewer,
        system=False,
    )


def test_transition_table_covers_declared_edges() -> None:
    edges = {(t.from_status, t.to_status) for t in TRANSITIONS}
    expected = {
        (CaseStatus.submitted, CaseStatus.analyzing),
        (CaseStatus.analyzing, CaseStatus.approved),
        (CaseStatus.analyzing, CaseStatus.pending_review),
        (CaseStatus.pending_review, CaseStatus.approved),
        (CaseStatus.pending_review, CaseStatus.rejected),
        (CaseStatus.approved, CaseStatus.refunded),
    }
    assert edges == expected


def test_get_allowed_targets_submitted() -> None:
    targets = get_allowed_targets(CaseStatus.submitted, Role.customer)
    assert targets == [CaseStatus.analyzing]


def test_get_allowed_targets_pending_review_reviewer() -> None:
    targets = set(get_allowed_targets(CaseStatus.pending_review, Role.reviewer))
    assert targets == {CaseStatus.approved, CaseStatus.rejected}


def test_get_allowed_targets_system_analyzing() -> None:
    targets = set(get_allowed_targets(CaseStatus.analyzing, Role.customer, system=True))
    assert targets == {CaseStatus.approved, CaseStatus.pending_review}