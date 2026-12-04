"""Refund orchestration with idempotency."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.core.deps import AuthContext
from app.core.errors import AppError
from app.core.permissions import Permission
from app.domains.audit import service as audit_service
from app.domains.models import Refund, RefundStatus, ReturnCaseStatus
from app.domains.refunds.gateway import SimulatedGateway
from app.domains.refunds.schemas import RefundCreateRequest
from app.domains.returns import repository as returns_repo
from app.domains.returns.transitions import apply_transition


def _get_refund_by_key(
    session: Session, *, tenant_id: UUID, idempotency_key: str
) -> Refund | None:
    stmt = select(Refund).where(
        Refund.tenant_id == tenant_id,
        Refund.idempotency_key == idempotency_key,
    )
    return session.execute(stmt).scalar_one_or_none()


def create_refund(
    session: Session,
    ctx: "AuthContext",
    payload: RefundCreateRequest,
    *,
    idempotency_key: str,
    gateway: SimulatedGateway | None = None,
) -> Refund:
    ctx.require(Permission.refunds_create)
    gateway = gateway or SimulatedGateway()

    existing = _get_refund_by_key(
        session, tenant_id=ctx.tenant_id, idempotency_key=idempotency_key
    )
    if existing is not None:
        if existing.return_case_id != payload.return_case_id:
            raise AppError(
                "conflict",
                "Idempotency key already used for a different refund",
                409,
            )
        if existing.amount_cents != payload.amount_cents or existing.currency != payload.currency:
            raise AppError(
                "conflict",
                "Idempotency key replay with different refund payload",
                409,
            )
        return existing

    case = returns_repo.require_case(session, payload.return_case_id)
    if case.status != ReturnCaseStatus.approved:
        raise AppError(
            "invalid_state",
            "Refunds are only allowed for approved return cases",
            409,
            details={"status": case.status.value},
        )

    refund = Refund(
        tenant_id=ctx.tenant_id,
        return_case_id=payload.return_case_id,
        amount_cents=payload.amount_cents,
        currency=payload.currency.upper(),
        status=RefundStatus.pending,
        idempotency_key=idempotency_key,
    )
    session.add(refund)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError:
        existing = _get_refund_by_key(
            session, tenant_id=ctx.tenant_id, idempotency_key=idempotency_key
        )
        if existing is not None:
            return existing
        raise

    result = gateway.process_refund(
        amount_cents=refund.amount_cents,
        currency=refund.currency,
        idempotency_key=idempotency_key,
    )

    if not result.success:
        refund.status = RefundStatus.failed
        refund.error_message = result.error_message or "Gateway declined refund"
        session.flush()
        return refund

    refund.status = RefundStatus.succeeded
    refund.gateway_ref = result.gateway_ref

    apply_transition(
        case.status,
        ReturnCaseStatus.refunded,
        ctx.role,
        system=False,
    )
    returns_repo.update_case_versioned(
        session,
        case.id,
        version=case.version,
        values={"status": ReturnCaseStatus.refunded},
    )
    audit_service.log_refund(
        session,
        tenant_id=ctx.tenant_id,
        actor_user_id=ctx.user_id,
        return_case_id=case.id,
        refund_id=refund.id,
        amount_cents=refund.amount_cents,
        currency=refund.currency,
        gateway_ref=refund.gateway_ref,
    )
    session.flush()
    return refund