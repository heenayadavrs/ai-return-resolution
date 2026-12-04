"""Tenant administration services."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.deps import AuthContext
from app.core.errors import AppError
from app.core.permissions import Permission
from app.domains.audit import service as audit_service
from app.domains.models import User
from app.domains.tenants import repository as repo
from app.domains.tenants.schemas import (
    MembershipResponse,
    MembershipRoleUpdateRequest,
    TenantMeResponse,
)


def get_current_tenant(session: Session, ctx: AuthContext) -> TenantMeResponse:
    ctx.require(Permission.tenants_read)
    tenant = repo.require_tenant(session, ctx.tenant_id)
    return TenantMeResponse.model_validate(tenant)


def list_memberships(session: Session, ctx: AuthContext) -> list[MembershipResponse]:
    ctx.require(Permission.users_manage)
    rows = repo.list_memberships(session, tenant_id=ctx.tenant_id)
    return [
        MembershipResponse(
            id=membership.id,
            user_id=user.id,
            email=user.email,
            role=membership.role,
            created_at=membership.created_at,
        )
        for membership, user in rows
    ]


def update_member_role(
    session: Session,
    ctx: AuthContext,
    membership_id: UUID,
    payload: MembershipRoleUpdateRequest,
) -> MembershipResponse:
    ctx.require(Permission.users_manage)
    membership = repo.get_membership(
        session, tenant_id=ctx.tenant_id, membership_id=membership_id
    )
    if membership is None:
        raise AppError("not_found", "Membership not found", 404)
    if membership.user_id == ctx.user_id:
        raise AppError("forbidden", "Cannot change your own role", 403)

    old_role = membership.role.value
    updated = repo.update_membership_role(session, membership, role=payload.role)
    audit_service.log_permission_change(
        session,
        tenant_id=ctx.tenant_id,
        actor_user_id=ctx.user_id,
        target_user_id=updated.user_id,
        old_role=old_role,
        new_role=updated.role.value,
    )

    user = session.get(User, updated.user_id)
    if user is None:
        raise AppError("not_found", "User not found for membership", 404)
    return MembershipResponse(
        id=updated.id,
        user_id=updated.user_id,
        email=user.email,
        role=updated.role,
        created_at=updated.created_at,
    )