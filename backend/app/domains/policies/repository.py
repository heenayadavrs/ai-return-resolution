"""Policy persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.models import Policy, PolicyVersion, PolicyVersionStatus


def list_policies(session: Session) -> list[Policy]:
    stmt = select(Policy).order_by(Policy.created_at.desc())
    return list(session.execute(stmt).scalars().all())


def get_policy(session: Session, policy_id: UUID) -> Policy | None:
    return session.get(Policy, policy_id)


def require_policy(session: Session, policy_id: UUID) -> Policy:
    policy = get_policy(session, policy_id)
    if policy is None:
        raise AppError("not_found", "Policy not found", 404)
    return policy


def create_policy(session: Session, *, tenant_id: UUID, name: str) -> Policy:
    policy = Policy(tenant_id=tenant_id, name=name)
    session.add(policy)
    session.flush()
    return policy


def list_versions(session: Session, policy_id: UUID) -> list[PolicyVersion]:
    stmt = (
        select(PolicyVersion)
        .where(PolicyVersion.policy_id == policy_id)
        .order_by(PolicyVersion.version.desc())
    )
    return list(session.execute(stmt).scalars().all())


def get_version(session: Session, version_id: UUID) -> PolicyVersion | None:
    return session.get(PolicyVersion, version_id)


def require_version(session: Session, version_id: UUID) -> PolicyVersion:
    version = get_version(session, version_id)
    if version is None:
        raise AppError("not_found", "Policy version not found", 404)
    return version


def _next_version_number(session: Session, policy_id: UUID) -> int:
    current = session.execute(
        select(func.coalesce(func.max(PolicyVersion.version), 0)).where(
            PolicyVersion.policy_id == policy_id
        )
    ).scalar_one()
    return int(current) + 1


def create_draft_version(
    session: Session,
    *,
    tenant_id: UUID,
    policy_id: UUID,
    rules: dict[str, Any],
    thresholds: dict[str, Any],
) -> PolicyVersion:
    require_policy(session, policy_id)
    version = PolicyVersion(
        tenant_id=tenant_id,
        policy_id=policy_id,
        version=_next_version_number(session, policy_id),
        rules=rules,
        thresholds=thresholds,
        status=PolicyVersionStatus.draft,
    )
    session.add(version)
    session.flush()
    return version


def update_draft_version(
    session: Session,
    version: PolicyVersion,
    *,
    rules: dict[str, Any] | None = None,
    thresholds: dict[str, Any] | None = None,
) -> PolicyVersion:
    if version.status == PolicyVersionStatus.published:
        raise AppError(
            "immutable",
            "Published policy versions cannot be modified",
            409,
            details={"version_id": str(version.id)},
        )
    if rules is not None:
        version.rules = rules
    if thresholds is not None:
        version.thresholds = thresholds
    session.flush()
    return version


def publish_version(
    session: Session,
    version: PolicyVersion,
    *,
    publisher_id: UUID,
) -> PolicyVersion:
    if version.status == PolicyVersionStatus.published:
        raise AppError("conflict", "Policy version is already published", 409)
    version.status = PolicyVersionStatus.published
    version.published_at = datetime.now(timezone.utc)
    version.published_by = publisher_id
    session.flush()
    return version