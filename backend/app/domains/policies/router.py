"""Policy HTTP routes (/v1/policies)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthContext, get_auth_context
from app.domains.policies import service
from app.domains.policies.schemas import (
    PolicyCreateRequest,
    PolicyDetailResponse,
    PolicyResponse,
    PolicyVersionCreateRequest,
    PolicyVersionResponse,
    PolicyVersionUpdateRequest,
)

router = APIRouter(prefix="/v1/policies", tags=["policies"])


@router.get("", response_model=list[PolicyResponse])
def list_policies(
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> list[PolicyResponse]:
    return service.list_policies(db, ctx)


@router.post("", response_model=PolicyResponse, status_code=201)
def create_policy(
    body: PolicyCreateRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> PolicyResponse:
    policy = service.create_policy(db, ctx, body)
    db.commit()
    db.refresh(policy)
    return PolicyResponse.model_validate(policy)


@router.get("/{policy_id}", response_model=PolicyDetailResponse)
def get_policy(
    policy_id: UUID,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> PolicyDetailResponse:
    return service.get_policy_detail(db, ctx, policy_id)


@router.post("/{policy_id}/versions", response_model=PolicyVersionResponse, status_code=201)
def create_version(
    policy_id: UUID,
    body: PolicyVersionCreateRequest | None = None,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> PolicyVersionResponse:
    version = service.create_version(db, ctx, policy_id, body)
    db.commit()
    db.refresh(version)
    return PolicyVersionResponse.model_validate(version)


@router.patch("/versions/{version_id}", response_model=PolicyVersionResponse)
def update_version(
    version_id: UUID,
    body: PolicyVersionUpdateRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> PolicyVersionResponse:
    version = service.update_version(db, ctx, version_id, body)
    db.commit()
    db.refresh(version)
    return PolicyVersionResponse.model_validate(version)


@router.post("/versions/{version_id}/publish", response_model=PolicyVersionResponse)
def publish_version(
    version_id: UUID,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_auth_context),
) -> PolicyVersionResponse:
    version = service.publish_version(db, ctx, version_id)
    db.commit()
    db.refresh(version)
    return PolicyVersionResponse.model_validate(version)