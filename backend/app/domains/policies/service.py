"""Policy application services."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.deps import AuthContext
from app.core.errors import AppError
from app.core.permissions import Permission
from app.domains.audit import service as audit_service
from app.domains.policies import repository as repo
from app.domains.policies.evaluator import default_policy_document
from app.domains.policies.schemas import (
    PolicyCreateRequest,
    PolicyDetailResponse,
    PolicyResponse,
    PolicyVersionCreateRequest,
    PolicyVersionResponse,
    PolicyVersionUpdateRequest,
)
from app.domains.models import Policy, PolicyVersion


def create_policy(
    session: Session,
    ctx: AuthContext,
    payload: PolicyCreateRequest,
) -> Policy:
    ctx.require(Permission.policies_write)
    return repo.create_policy(session, tenant_id=ctx.tenant_id, name=payload.name)


def get_policy_detail(session: Session, ctx: AuthContext, policy_id: UUID) -> PolicyDetailResponse:
    ctx.require(Permission.policies_read)
    policy = repo.require_policy(session, policy_id)
    versions = repo.list_versions(session, policy_id)
    return PolicyDetailResponse(
        policy=PolicyResponse.model_validate(policy),
        versions=[PolicyVersionResponse.model_validate(v) for v in versions],
    )


def list_policies(session: Session, ctx: AuthContext) -> list[PolicyResponse]:
    ctx.require(Permission.policies_read)
    return [PolicyResponse.model_validate(p) for p in repo.list_policies(session)]


def create_version(
    session: Session,
    ctx: AuthContext,
    policy_id: UUID,
    payload: PolicyVersionCreateRequest | None = None,
) -> PolicyVersion:
    ctx.require(Permission.policies_write)
    defaults = default_policy_document()
    body = payload or PolicyVersionCreateRequest()
    rules = body.rules or defaults["rules"]
    thresholds = body.thresholds or defaults["thresholds"]
    if not thresholds:
        thresholds = defaults["thresholds"]
    return repo.create_draft_version(
        session,
        tenant_id=ctx.tenant_id,
        policy_id=policy_id,
        rules=rules,
        thresholds=thresholds,
    )


def update_version(
    session: Session,
    ctx: AuthContext,
    version_id: UUID,
    payload: PolicyVersionUpdateRequest,
) -> PolicyVersion:
    ctx.require(Permission.policies_write)
    version = repo.require_version(session, version_id)
    return repo.update_draft_version(
        session,
        version,
        rules=payload.rules,
        thresholds=payload.thresholds,
    )


def publish_version(
    session: Session,
    ctx: AuthContext,
    version_id: UUID,
) -> PolicyVersion:
    ctx.require(Permission.policies_publish)
    version = repo.require_version(session, version_id)
    published = repo.publish_version(session, version, publisher_id=ctx.user_id)
    audit_service.log_policy_publish(
        session,
        tenant_id=ctx.tenant_id,
        actor_user_id=ctx.user_id,
        policy_id=published.policy_id,
        policy_version_id=published.id,
        version_number=published.version,
    )
    return published