"""Tenant audit log helpers."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.models import TenantAuditEvent


def _log_event(
    session: Session,
    *,
    tenant_id: UUID,
    event_type: str,
    actor_user_id: UUID | None = None,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> TenantAuditEvent:
    row = TenantAuditEvent(
        tenant_id=tenant_id,
        event_type=event_type,
        actor_user_id=actor_user_id,
        resource_type=resource_type,
        resource_id=resource_id,
        payload=payload or {},
    )
    session.add(row)
    session.flush()
    return row


def log_login(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    email: str,
) -> TenantAuditEvent:
    return _log_event(
        session,
        tenant_id=tenant_id,
        event_type="auth.login",
        actor_user_id=actor_user_id,
        resource_type="user",
        resource_id=actor_user_id,
        payload={"email": email},
    )


def log_transition(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID | None,
    return_case_id: UUID,
    from_status: str,
    to_status: str,
) -> TenantAuditEvent:
    return _log_event(
        session,
        tenant_id=tenant_id,
        event_type="case.transition",
        actor_user_id=actor_user_id,
        resource_type="return_case",
        resource_id=return_case_id,
        payload={"from_status": from_status, "to_status": to_status},
    )


def log_override(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    return_case_id: UUID,
    outcome: str,
    reason: str | None = None,
) -> TenantAuditEvent:
    return _log_event(
        session,
        tenant_id=tenant_id,
        event_type="case.override",
        actor_user_id=actor_user_id,
        resource_type="return_case",
        resource_id=return_case_id,
        payload={"outcome": outcome, "reason": reason},
    )


def log_policy_publish(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    policy_id: UUID,
    policy_version_id: UUID,
    version_number: int,
) -> TenantAuditEvent:
    return _log_event(
        session,
        tenant_id=tenant_id,
        event_type="policy.publish",
        actor_user_id=actor_user_id,
        resource_type="policy_version",
        resource_id=policy_version_id,
        payload={
            "policy_id": str(policy_id),
            "version": version_number,
        },
    )


def log_refund(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    return_case_id: UUID,
    refund_id: UUID,
    amount_cents: int,
    currency: str,
    gateway_ref: str | None,
) -> TenantAuditEvent:
    return _log_event(
        session,
        tenant_id=tenant_id,
        event_type="refund.created",
        actor_user_id=actor_user_id,
        resource_type="refund",
        resource_id=refund_id,
        payload={
            "return_case_id": str(return_case_id),
            "amount_cents": amount_cents,
            "currency": currency,
            "gateway_ref": gateway_ref,
        },
    )


def log_permission_change(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    target_user_id: UUID,
    old_role: str,
    new_role: str,
) -> TenantAuditEvent:
    return _log_event(
        session,
        tenant_id=tenant_id,
        event_type="permission.role_change",
        actor_user_id=actor_user_id,
        resource_type="membership",
        resource_id=target_user_id,
        payload={
            "target_user_id": str(target_user_id),
            "old_role": old_role,
            "new_role": new_role,
        },
    )


def list_events(
    session: Session,
    *,
    event_type: str | None = None,
    actor_user_id: UUID | None = None,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[TenantAuditEvent]:
    stmt = select(TenantAuditEvent).order_by(TenantAuditEvent.created_at.desc())
    if event_type:
        stmt = stmt.where(TenantAuditEvent.event_type == event_type)
    if actor_user_id:
        stmt = stmt.where(TenantAuditEvent.actor_user_id == actor_user_id)
    if resource_type:
        stmt = stmt.where(TenantAuditEvent.resource_type == resource_type)
    if resource_id:
        stmt = stmt.where(TenantAuditEvent.resource_id == resource_id)
    stmt = stmt.limit(limit).offset(offset)
    return list(session.execute(stmt).scalars().all())