"""Policy API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.models import PolicyVersionStatus


class PolicyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class PolicyVersionCreateRequest(BaseModel):
    rules: dict[str, Any] = Field(default_factory=dict)
    thresholds: dict[str, Any] = Field(default_factory=dict)


class PolicyVersionUpdateRequest(BaseModel):
    rules: dict[str, Any] | None = None
    thresholds: dict[str, Any] | None = None


class PolicyResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PolicyVersionResponse(BaseModel):
    id: UUID
    policy_id: UUID
    version: int
    rules: dict[str, Any]
    thresholds: dict[str, Any]
    status: PolicyVersionStatus
    published_at: datetime | None
    published_by: UUID | None

    model_config = {"from_attributes": True}


class PolicyDetailResponse(BaseModel):
    policy: PolicyResponse
    versions: list[PolicyVersionResponse]