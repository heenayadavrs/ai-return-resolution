"""Return case persistence helpers (tenant scope via RLS)."""

from __future__ import annotations

import uuid
from typing import Any, Sequence
from uuid import UUID

from sqlalchemy import Select, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.domains.models import (
    CaseEvent,
    OutboxEvent,
    ReturnCase,
    ReturnCaseStatus,
    ReturnImage,
    ReturnItem,
    ReviewerComment,
)


def create_case(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    order_id: UUID,
    customer_reason: str,
    policy_eligible: bool,
    items: Sequence[tuple[UUID, int]],
    images: Sequence[dict[str, Any]] | None = None,
    priority: int = 0,
) -> ReturnCase:
    case = ReturnCase(
        tenant_id=tenant_id,
        customer_id=customer_id,
        order_id=order_id,
        customer_reason=customer_reason,
        policy_eligible=policy_eligible,
        status=ReturnCaseStatus.submitted,
        priority=priority,
    )
    session.add(case)
    session.flush()

    for product_id, quantity in items:
        session.add(
            ReturnItem(
                tenant_id=tenant_id,
                return_case_id=case.id,
                product_id=product_id,
                quantity=quantity,
            )
        )

    for image in images or []:
        session.add(
            ReturnImage(
                tenant_id=tenant_id,
                return_case_id=case.id,
                object_key=image["object_key"],
                content_type=image["content_type"],
                size_bytes=image["size_bytes"],
                sha256=image.get("sha256"),
            )
        )

    session.flush()
    return case


def get_case(
    session: Session,
    case_id: UUID,
    *,
    customer_id: UUID | None = None,
    for_update: bool = False,
) -> ReturnCase | None:
    stmt: Select[tuple[ReturnCase]] = (
        select(ReturnCase)
        .where(ReturnCase.id == case_id)
        .options(
            selectinload(ReturnCase.items),
            selectinload(ReturnCase.images),
            selectinload(ReturnCase.decisions),
            selectinload(ReturnCase.case_events),
            selectinload(ReturnCase.reviewer_comments),
        )
    )
    if customer_id is not None:
        stmt = stmt.where(ReturnCase.customer_id == customer_id)
    if for_update:
        stmt = stmt.with_for_update()
    return session.execute(stmt).scalar_one_or_none()


def require_case(
    session: Session,
    case_id: UUID,
    *,
    customer_id: UUID | None = None,
) -> ReturnCase:
    case = get_case(session, case_id, customer_id=customer_id)
    if case is None:
        raise AppError("not_found", "Return case not found", 404)
    return case


def list_cases(
    session: Session,
    *,
    status: ReturnCaseStatus | None = None,
    statuses: Sequence[ReturnCaseStatus] | None = None,
    exclude_statuses: Sequence[ReturnCaseStatus] | None = None,
    assigned_to: UUID | None = None,
    customer_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ReturnCase]:
    stmt = select(ReturnCase).order_by(ReturnCase.created_at.desc())
    if status is not None:
        stmt = stmt.where(ReturnCase.status == status)
    if statuses:
        stmt = stmt.where(ReturnCase.status.in_(list(statuses)))
    if exclude_statuses:
        stmt = stmt.where(ReturnCase.status.not_in(list(exclude_statuses)))
    if assigned_to is not None:
        stmt = stmt.where(ReturnCase.assigned_to == assigned_to)
    if customer_id is not None:
        stmt = stmt.where(ReturnCase.customer_id == customer_id)
    stmt = stmt.limit(limit).offset(offset)
    return list(session.execute(stmt).scalars().all())


def update_case_versioned(
    session: Session,
    case_id: UUID,
    *,
    version: int,
    values: dict[str, Any],
) -> ReturnCase:
    if not values:
        raise AppError("validation_error", "No fields to update", 422)
    next_version = version + 1
    payload = {**values, "version": next_version}
    stmt = (
        update(ReturnCase)
        .where(ReturnCase.id == case_id, ReturnCase.version == version)
        .values(**payload)
        .returning(ReturnCase)
    )
    row = session.execute(stmt).scalar_one_or_none()
    if row is None:
        raise AppError(
            "conflict",
            "Case was updated by another request; refresh and retry",
            409,
            details={"case_id": str(case_id), "expected_version": version},
        )
    session.flush()
    return row


def add_case_event(
    session: Session,
    *,
    tenant_id: UUID,
    return_case_id: UUID,
    event_type: str,
    actor_user_id: UUID | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
) -> CaseEvent:
    event = CaseEvent(
        tenant_id=tenant_id,
        return_case_id=return_case_id,
        event_type=event_type,
        actor_user_id=actor_user_id,
        before_state=before_state,
        after_state=after_state,
        payload=payload or {},
    )
    session.add(event)
    session.flush()
    return event


def add_outbox_event(
    session: Session,
    *,
    tenant_id: UUID,
    aggregate_type: str,
    aggregate_id: UUID,
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> OutboxEvent:
    event = OutboxEvent(
        tenant_id=tenant_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=payload or {},
    )
    session.add(event)
    session.flush()
    return event


def assign_case(
    session: Session,
    case_id: UUID,
    *,
    version: int,
    assignee_user_id: UUID | None,
) -> ReturnCase:
    return update_case_versioned(
        session,
        case_id,
        version=version,
        values={"assigned_to": assignee_user_id},
    )


def add_reviewer_comment(
    session: Session,
    *,
    tenant_id: UUID,
    return_case_id: UUID,
    author_user_id: UUID,
    body: str,
) -> ReviewerComment:
    comment = ReviewerComment(
        tenant_id=tenant_id,
        return_case_id=return_case_id,
        author_user_id=author_user_id,
        body=body,
    )
    session.add(comment)
    session.flush()
    return comment