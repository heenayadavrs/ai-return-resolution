"""Auth persistence: users, memberships, refresh-token rotation."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_token, new_refresh_token, refresh_expiry
from app.domains.models import (
    Customer,
    Membership,
    MembershipRole,
    RefreshToken,
    Tenant,
    User,
)


def get_user(db: Session, user_id: UUID) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    stmt = select(User).where(User.email == email)
    return db.execute(stmt).scalar_one_or_none()


def create_user(db: Session, *, email: str, password_hash: str) -> User:
    user = User(email=email, password_hash=password_hash, is_active=True)
    db.add(user)
    db.flush()
    return user


def get_tenant_by_slug(db: Session, slug: str) -> Tenant | None:
    stmt = select(Tenant).where(Tenant.slug == slug)
    return db.execute(stmt).scalar_one_or_none()


def create_tenant(db: Session, *, name: str, slug: str) -> Tenant:
    tenant = Tenant(name=name, slug=slug, settings={})
    db.add(tenant)
    db.flush()
    return tenant


def get_membership(
    db: Session, *, user_id: UUID, tenant_id: UUID
) -> Membership | None:
    stmt = select(Membership).where(
        Membership.user_id == user_id,
        Membership.tenant_id == tenant_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def create_membership(
    db: Session,
    *,
    tenant_id: UUID,
    user_id: UUID,
    role: MembershipRole,
) -> Membership:
    membership = Membership(tenant_id=tenant_id, user_id=user_id, role=role)
    db.add(membership)
    db.flush()
    return membership


def get_customer_id_for_user(
    db: Session, *, user_id: UUID, tenant_id: UUID
) -> UUID | None:
    stmt = select(Customer.id).where(
        Customer.user_id == user_id,
        Customer.tenant_id == tenant_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def create_refresh_token_row(
    db: Session,
    *,
    user_id: UUID,
    tenant_id: UUID,
    raw_token: str | None = None,
    family_id: UUID | None = None,
) -> tuple[RefreshToken, str]:
    raw = raw_token or new_refresh_token()
    now = datetime.now(timezone.utc)
    row = RefreshToken(
        user_id=user_id,
        tenant_id=tenant_id,
        token_hash=hash_token(raw),
        family_id=family_id or uuid4(),
        expires_at=refresh_expiry(),
        created_at=now,
    )
    db.add(row)
    db.flush()
    return row, raw


def get_by_hash(db: Session, token_hash: str) -> RefreshToken | None:
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    return db.execute(stmt).scalar_one_or_none()


def revoke_family(db: Session, family_id: UUID) -> None:
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def rotate_refresh(db: Session, raw_token: str) -> tuple[RefreshToken, str, User, UUID]:
    """Rotate refresh token; on reuse, revoke the whole family and raise."""
    token_hash = hash_token(raw_token)
    row = get_by_hash(db, token_hash)
    if row is None:
        raise AppError("unauthorized", "Invalid refresh token", 401)

    if row.revoked_at is not None or row.replaced_by is not None:
        revoke_family(db, row.family_id)
        db.flush()
        raise AppError("unauthorized", "Refresh token reuse detected", 401)

    now = datetime.now(timezone.utc)
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise AppError("unauthorized", "Refresh token expired", 401)

    user = get_user(db, row.user_id)
    if user is None or not user.is_active:
        raise AppError("unauthorized", "User not found or inactive", 401)

    new_row, new_raw = create_refresh_token_row(
        db,
        user_id=row.user_id,
        tenant_id=row.tenant_id,
        family_id=row.family_id,
    )
    row.replaced_by = new_row.id
    row.revoked_at = now
    db.flush()
    return new_row, new_raw, user, row.tenant_id