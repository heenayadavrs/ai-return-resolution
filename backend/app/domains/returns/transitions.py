"""Return case status transition table and guards."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import AppError
from app.core.permissions import Permission, Role, has_permission
from app.domains.models import ReturnCaseStatus as CaseStatus

_ALL_ROLES = frozenset({Role.admin, Role.reviewer, Role.customer})
_REVIEW_ROLES = frozenset({Role.admin, Role.reviewer})
_REFUND_ROLES = frozenset({Role.admin, Role.reviewer})
_TRIGGER_ANALYSIS_ROLES = frozenset({Role.admin, Role.reviewer, Role.customer})


@dataclass(frozen=True)
class Transition:
    from_status: CaseStatus
    to_status: CaseStatus
    allowed_roles: frozenset[Role]
    guard_name: str | None = None
    system_only: bool = False


TRANSITIONS: list[Transition] = [
    Transition(
        CaseStatus.submitted,
        CaseStatus.analyzing,
        _TRIGGER_ANALYSIS_ROLES,
        guard_name="start_analysis",
    ),
    Transition(
        CaseStatus.analyzing,
        CaseStatus.approved,
        _ALL_ROLES,
        system_only=True,
    ),
    Transition(
        CaseStatus.analyzing,
        CaseStatus.pending_review,
        _ALL_ROLES,
        system_only=True,
    ),
    Transition(
        CaseStatus.pending_review,
        CaseStatus.approved,
        _REVIEW_ROLES,
    ),
    Transition(
        CaseStatus.pending_review,
        CaseStatus.rejected,
        _REVIEW_ROLES,
    ),
    Transition(
        CaseStatus.approved,
        CaseStatus.refunded,
        _REFUND_ROLES,
        guard_name="refunds_create",
    ),
]

_TRANSITION_INDEX: dict[tuple[CaseStatus, CaseStatus], Transition] = {
    (t.from_status, t.to_status): t for t in TRANSITIONS
}


def _find_transition(from_status: CaseStatus, to_status: CaseStatus) -> Transition | None:
    return _TRANSITION_INDEX.get((from_status, to_status))


def _guard_allows(transition: Transition, role: Role) -> bool:
    if transition.guard_name is None:
        return True
    if transition.guard_name == "refunds_create":
        return has_permission(role, Permission.refunds_create)
    return True


def can_transition(
    from_status: CaseStatus,
    to_status: CaseStatus,
    role: Role,
    *,
    system: bool = False,
) -> bool:
    transition = _find_transition(from_status, to_status)
    if transition is None:
        return False
    if transition.system_only:
        return system
    if role not in transition.allowed_roles:
        return False
    return _guard_allows(transition, role)


def assert_can_transition(
    from_status: CaseStatus,
    to_status: CaseStatus,
    role: Role,
    *,
    system: bool = False,
) -> Transition:
    transition = _find_transition(from_status, to_status)
    if transition is None:
        raise AppError(
            "invalid_transition",
            f"Cannot transition from {from_status.value} to {to_status.value}",
            409,
            details={"from": from_status.value, "to": to_status.value},
        )
    if transition.system_only and not system:
        raise AppError(
            "invalid_transition",
            f"Transition {from_status.value} → {to_status.value} requires system actor",
            409,
        )
    if not transition.system_only and role not in transition.allowed_roles:
        raise AppError(
            "forbidden",
            f"Role {role.value} may not perform this transition",
            403,
        )
    if not transition.system_only and not _guard_allows(transition, role):
        raise AppError(
            "forbidden",
            f"Missing guard permission for transition: {transition.guard_name}",
            403,
        )
    return transition


def apply_transition(
    from_status: CaseStatus,
    to_status: CaseStatus,
    role: Role,
    *,
    system: bool = False,
) -> CaseStatus:
    """Validate and return the target status (raises AppError if illegal)."""
    assert_can_transition(from_status, to_status, role, system=system)
    return to_status


def get_allowed_targets(
    from_status: CaseStatus,
    role: Role,
    *,
    system: bool = False,
) -> list[CaseStatus]:
    targets: list[CaseStatus] = []
    for transition in TRANSITIONS:
        if transition.from_status != from_status:
            continue
        if can_transition(from_status, transition.to_status, role, system=system):
            targets.append(transition.to_status)
    return targets