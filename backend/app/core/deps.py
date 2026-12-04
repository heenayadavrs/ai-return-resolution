"""FastAPI dependencies: auth, tenant RLS context, permissions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db, set_tenant_context
from app.core.errors import AppError
from app.core.logging import tenant_id_ctx
from app.core.permissions import Permission, Role, has_permission
from app.core.security import decode_access_token
from app.domains.auth import repository as auth_repo

bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user_id: UUID
    tenant_id: UUID
    role: Role
    email: str
    customer_id: UUID | None = None

    def require(self, permission: Permission) -> None:
        if not has_permission(self.role, permission):
            raise AppError(
                "forbidden",
                f"Missing permission: {permission.value}",
                403,
            )


def get_auth_context(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer)
    ] = None,
    db: Session = Depends(get_db),
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise AppError("unauthorized", "Authentication required", 401)
    payload = decode_access_token(credentials.credentials)
    user_id = UUID(payload["sub"])
    tenant_id = UUID(payload["tenant_id"])
    role = Role(payload["role"])

    # Set RLS before any tenant-scoped query.
    set_tenant_context(db, tenant_id)
    tenant_id_ctx.set(str(tenant_id))

    user = auth_repo.get_user(db, user_id)
    if user is None or not user.is_active:
        raise AppError("unauthorized", "User not found or inactive", 401)

    membership = auth_repo.get_membership(db, user_id=user_id, tenant_id=tenant_id)
    if membership is None:
        raise AppError("forbidden", "No membership for tenant", 403)

    customer_id = auth_repo.get_customer_id_for_user(db, user_id=user_id, tenant_id=tenant_id)

    return AuthContext(
        user_id=user_id,
        tenant_id=tenant_id,
        role=Role(membership.role),
        email=user.email,
        customer_id=customer_id,
    )


def require_permission(permission: Permission):
    def _dep(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        ctx.require(permission)
        return ctx

    return _dep


OptionalAuth = Annotated[AuthContext | None, Depends(get_auth_context)]
