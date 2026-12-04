"""Tenant admin HTTP routes (/v1/tenants)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context
from app.domains.tenants import service
from app.domains.tenants.schemas import (
    MembershipResponse,
    MembershipRoleUpdateRequest,
    TenantMeResponse,
)

router = APIRouter(prefix="/v1/tenants", tags=["tenants"])


@router.get("/me", response_model=TenantMeResponse)
def tenant_me(
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> TenantMeResponse:
    return service.get_current_tenant(db, ctx)


@router.get("/memberships", response_model=list[MembershipResponse])
def list_memberships(
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> list[MembershipResponse]:
    return service.list_memberships(db, ctx)


@router.patch("/memberships/{membership_id}", response_model=MembershipResponse)
def patch_membership_role(
    membership_id: UUID,
    body: MembershipRoleUpdateRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> MembershipResponse:
    result = service.update_member_role(db, ctx, membership_id, body)
    db.commit()
    return result