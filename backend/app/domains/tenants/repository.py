"""Tenant and membership persistence."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.models import Membership, MembershipRole, Tenant, User


def get_tenant(session: Session, tenant_id: UUID) -> Tenant | None:
    return session.get(Tenant, tenant_id)


def require_tenant(session: Session, tenant_id: UUID) -> Tenant:
    tenant = get_tenant(session, tenant_id)
    if tenant is None:
        raise AppError("not_found", "Tenant not found", 404)
    return tenant


def list_memberships(session: Session, *, tenant_id: UUID) -> list[tuple[Membership, User]]:
    stmt = (
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == tenant_id)
        .order_by(Membership.created_at.asc())
    )
    return list(session.execute(stmt).all())


def get_membership(
    session: Session, *, tenant_id: UUID, membership_id: UUID
) -> Membership | None:
    stmt = select(Membership).where(
        Membership.id == membership_id,
        Membership.tenant_id == tenant_id,
    )
    return session.execute(stmt).scalar_one_or_none()


def update_membership_role(
    session: Session,
    membership: Membership,
    *,
    role: MembershipRole,
) -> Membership:
    membership.role = role
    session.flush()
    return membership