"""Return case application services."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import AuthContext
from app.core.errors import AppError
from app.core.permissions import Permission, Role
from app.domains.models import (
    AIAnalysis,
    Decision,
    DecisionOutcome,
    DecisionSource,
    ReturnCase,
    ReturnCaseStatus,
    ReviewerComment,
)
from app.domains.returns import repository as repo
from app.domains.returns.schemas import (
    AssignCaseRequest,
    CommentCreateRequest,
    ReviewAction,
    ReviewCaseRequest,
    SubmitReturnRequest,
)
from app.domains.returns.transitions import CaseStatus, apply_transition


def _case_state_snapshot(case: ReturnCase) -> dict[str, Any]:
    return {
        "status": case.status.value,
        "version": case.version,
        "assigned_to": str(case.assigned_to) if case.assigned_to else None,
    }


def submit_return(
    session: Session,
    ctx: AuthContext,
    payload: SubmitReturnRequest,
) -> ReturnCase:
    if ctx.customer_id is None:
        raise AppError(
            "forbidden",
            "Customer profile required to submit a return",
            403,
        )
    case = repo.create_case(
        session,
        tenant_id=ctx.tenant_id,
        customer_id=ctx.customer_id,
        order_id=payload.order_id,
        customer_reason=payload.customer_reason,
        policy_eligible=payload.policy_eligible,
        items=[(item.product_id, item.quantity) for item in payload.items],
        images=[img.model_dump() for img in payload.images],
        priority=payload.priority,
    )
    repo.add_outbox_event(
        session,
        tenant_id=ctx.tenant_id,
        aggregate_type="return_case",
        aggregate_id=case.id,
        event_type="return.submitted",
        payload={"return_case_id": str(case.id)},
    )
    repo.add_case_event(
        session,
        tenant_id=ctx.tenant_id,
        return_case_id=case.id,
        event_type="return.submitted",
        actor_user_id=ctx.user_id,
        after_state=_case_state_snapshot(case),
        payload={"order_id": str(payload.order_id)},
    )
    return case


def transition_case(
    session: Session,
    ctx: AuthContext,
    case_id: UUID,
    *,
    to_status: CaseStatus,
    version: int,
    system: bool = False,
) -> ReturnCase:
    customer_filter = ctx.customer_id if ctx.role == Role.customer else None
    case = repo.require_case(session, case_id, customer_id=customer_filter)
    if case.version != version:
        raise AppError(
            "conflict",
            "Case version mismatch",
            409,
            details={"expected": version, "actual": case.version},
        )

    apply_transition(case.status, to_status, ctx.role, system=system)

    before = _case_state_snapshot(case)
    updated = repo.update_case_versioned(
        session,
        case.id,
        version=version,
        values={"status": to_status},
    )
    repo.add_case_event(
        session,
        tenant_id=ctx.tenant_id,
        return_case_id=case.id,
        event_type="status.transition",
        actor_user_id=None if system else ctx.user_id,
        before_state=before,
        after_state=_case_state_snapshot(updated),
        payload={"to_status": to_status.value},
    )
    return repo.require_case(session, case.id, customer_id=customer_filter)


_APPROVED_OUTCOMES = frozenset(
    {
        DecisionOutcome.approved,
        DecisionOutcome.auto_approved,
        DecisionOutcome.seller_fault,
    }
)


def _resolve_review(
    action: ReviewAction,
    request: ReviewCaseRequest,
) -> tuple[DecisionOutcome, ReturnCaseStatus | None, str]:
    if action == ReviewAction.approve:
        return (
            DecisionOutcome.approved,
            ReturnCaseStatus.approved,
            request.explanation or "Approved by reviewer.",
        )
    if action == ReviewAction.reject:
        return (
            DecisionOutcome.rejected,
            ReturnCaseStatus.rejected,
            request.explanation or "Rejected by reviewer.",
        )
    assert request.outcome is not None
    explanation = request.explanation or ""
    if request.outcome in _APPROVED_OUTCOMES:
        return request.outcome, ReturnCaseStatus.approved, explanation
    if request.outcome == DecisionOutcome.rejected:
        return request.outcome, ReturnCaseStatus.rejected, explanation
    return request.outcome, None, explanation


def review_case(
    session: Session,
    ctx: AuthContext,
    case_id: UUID,
    request: ReviewCaseRequest,
) -> ReturnCase:
    case = repo.require_case(session, case_id)
    if case.status != ReturnCaseStatus.pending_review:
        raise AppError(
            "invalid_state",
            "Review is only allowed while case is pending_review",
            409,
            details={"status": case.status.value},
        )

    if request.action == ReviewAction.override:
        ctx.require(Permission.returns_override)
    else:
        ctx.require(Permission.returns_review)

    outcome, target_status, explanation = _resolve_review(request.action, request)

    before = _case_state_snapshot(case)
    updated = case
    if target_status is not None:
        apply_transition(case.status, target_status, ctx.role, system=False)
        updated = repo.update_case_versioned(
            session,
            case.id,
            version=request.version,
            values={"status": target_status},
        )
    elif case.version != request.version:
        raise AppError(
            "conflict",
            "Case version mismatch",
            409,
            details={"expected": request.version, "actual": case.version},
        )

    session.add(
        Decision(
            tenant_id=ctx.tenant_id,
            return_case_id=case.id,
            source=DecisionSource.human,
            outcome=outcome,
            rule_ids=[],
            explanation=explanation,
            actor_user_id=ctx.user_id,
            input_snapshot={
                "action": request.action.value,
                "comment": request.comment,
            },
        )
    )

    if request.comment and request.comment.strip():
        repo.add_reviewer_comment(
            session,
            tenant_id=ctx.tenant_id,
            return_case_id=case.id,
            author_user_id=ctx.user_id,
            body=request.comment.strip(),
        )

    repo.add_case_event(
        session,
        tenant_id=ctx.tenant_id,
        return_case_id=case.id,
        event_type="case.reviewed",
        actor_user_id=ctx.user_id,
        before_state=before,
        after_state=_case_state_snapshot(updated),
        payload={
            "action": request.action.value,
            "outcome": outcome.value,
        },
    )
    return repo.require_case(session, case.id)


def assign_case(
    session: Session,
    ctx: AuthContext,
    case_id: UUID,
    request: AssignCaseRequest,
) -> ReturnCase:
    case = repo.require_case(session, case_id)
    before = _case_state_snapshot(case)
    updated = repo.assign_case(
        session,
        case.id,
        version=request.version,
        assignee_user_id=request.assignee_user_id,
    )
    repo.add_case_event(
        session,
        tenant_id=ctx.tenant_id,
        return_case_id=case.id,
        event_type="case.assigned",
        actor_user_id=ctx.user_id,
        before_state=before,
        after_state=_case_state_snapshot(updated),
        payload={"assignee_user_id": str(request.assignee_user_id) if request.assignee_user_id else None},
    )
    return repo.require_case(session, case.id)


def add_comment(
    session: Session,
    ctx: AuthContext,
    case_id: UUID,
    payload: CommentCreateRequest,
) -> ReviewerComment:
    repo.require_case(session, case_id)
    return repo.add_reviewer_comment(
        session,
        tenant_id=ctx.tenant_id,
        return_case_id=case_id,
        author_user_id=ctx.user_id,
        body=payload.body,
    )


def list_review_queue(session: Session, *, limit: int = 50, offset: int = 0) -> list[ReturnCase]:
    cases = repo.list_cases(
        session,
        status=ReturnCaseStatus.pending_review,
        limit=limit,
        offset=offset,
    )
    if not cases:
        return cases

    case_ids = [c.id for c in cases]
    latest_analysis: dict[UUID, float | None] = {}
    rows = session.execute(
        select(AIAnalysis.return_case_id, AIAnalysis.calibrated_match)
        .where(AIAnalysis.return_case_id.in_(case_ids))
        .order_by(AIAnalysis.created_at.desc())
    ).all()
    for return_case_id, score in rows:
        if return_case_id not in latest_analysis:
            latest_analysis[return_case_id] = score

    def sort_key(case: ReturnCase) -> tuple[int, float, float]:
        confidence = latest_analysis.get(case.id)
        conf_sort = -(confidence if confidence is not None else -1.0)
        return (-case.priority, conf_sort, -case.created_at.timestamp())

    return sorted(cases, key=sort_key)


def get_case_for_ctx(session: Session, ctx: AuthContext, case_id: UUID) -> ReturnCase:
    customer_filter = ctx.customer_id if ctx.role == Role.customer else None
    return repo.require_case(session, case_id, customer_id=customer_filter)


def list_cases_for_ctx(
    session: Session,
    ctx: AuthContext,
    *,
    status: ReturnCaseStatus | None = None,
    assigned_to: UUID | None = None,
    exclude_statuses: list[ReturnCaseStatus] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ReturnCase]:
    customer_filter = ctx.customer_id if ctx.role == Role.customer else None
    return repo.list_cases(
        session,
        status=status,
        assigned_to=assigned_to,
        exclude_statuses=exclude_statuses,
        customer_id=customer_filter,
        limit=limit,
        offset=offset,
    )