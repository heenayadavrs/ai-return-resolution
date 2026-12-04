"""Auth business logic: register, login, refresh, logout."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.core.settings import get_settings
from app.domains.audit import service as audit_service
from app.domains.auth import repository as repo
from app.domains.auth.schemas import RegisterRequest, TokenResponse
from app.domains.models import MembershipRole


def _token_response(
    db: Session,
    *,
    user_id: UUID,
    tenant_id: UUID,
    role: MembershipRole | str,
    email: str,
) -> TokenResponse:
    role_value = role.value if isinstance(role, MembershipRole) else str(role)
    access = create_access_token(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role_value,
        email=email,
    )
    _, refresh_raw = repo.create_refresh_token_row(
        db, user_id=user_id, tenant_id=tenant_id
    )
    settings = get_settings()
    return TokenResponse(
        access_token=access,
        refresh_token=refresh_raw,
        expires_in=settings.access_token_ttl_minutes * 60,
    )


def register_tenant_admin(db: Session, body: RegisterRequest) -> TokenResponse:
    if repo.get_user_by_email(db, body.email) is not None:
        raise AppError("conflict", "Email already registered", 409)
    if repo.get_tenant_by_slug(db, body.tenant_slug) is not None:
        raise AppError("conflict", "Tenant slug already taken", 409)

    tenant = repo.create_tenant(db, name=body.tenant_name, slug=body.tenant_slug)
    user = repo.create_user(
        db, email=str(body.email), password_hash=hash_password(body.password)
    )
    membership = repo.create_membership(
        db,
        tenant_id=tenant.id,
        user_id=user.id,
        role=body.role,
    )
    tokens = _token_response(
        db,
        user_id=user.id,
        tenant_id=tenant.id,
        role=membership.role,
        email=user.email,
    )
    db.commit()
    return tokens


def login(db: Session, *, email: str, password: str, tenant_slug: str) -> TokenResponse:
    user = repo.get_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        raise AppError("unauthorized", "Invalid email or password", 401)
    if not user.is_active:
        raise AppError("unauthorized", "User inactive", 401)

    tenant = repo.get_tenant_by_slug(db, tenant_slug)
    if tenant is None:
        raise AppError("unauthorized", "Invalid email or password", 401)

    membership = repo.get_membership(db, user_id=user.id, tenant_id=tenant.id)
    if membership is None:
        raise AppError("forbidden", "No membership for tenant", 403)

    audit_service.log_login(
        db,
        tenant_id=tenant.id,
        actor_user_id=user.id,
        email=user.email,
    )
    tokens = _token_response(
        db,
        user_id=user.id,
        tenant_id=tenant.id,
        role=membership.role,
        email=user.email,
    )
    db.commit()
    return tokens


def refresh(db: Session, raw_refresh_token: str) -> TokenResponse:
    new_row, new_raw, user, tenant_id = repo.rotate_refresh(db, raw_refresh_token)
    membership = repo.get_membership(db, user_id=user.id, tenant_id=tenant_id)
    if membership is None:
        raise AppError("forbidden", "No membership for tenant", 403)

    role_value = membership.role.value
    access = create_access_token(
        user_id=user.id,
        tenant_id=tenant_id,
        role=role_value,
        email=user.email,
    )
    settings = get_settings()
    db.commit()
    return TokenResponse(
        access_token=access,
        refresh_token=new_raw,
        expires_in=settings.access_token_ttl_minutes * 60,
    )


def logout(db: Session, raw_refresh_token: str) -> None:
    token_hash = hash_token(raw_refresh_token)
    row = repo.get_by_hash(db, token_hash)
    if row is None:
        return
    repo.revoke_family(db, row.family_id)
    db.commit()