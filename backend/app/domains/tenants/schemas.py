"""Tenant admin API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.models import MembershipRole


class TenantMeResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    settings: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class MembershipResponse(BaseModel):
    id: UUID
    user_id: UUID
    email: str
    role: MembershipRole
    created_at: datetime


class MembershipRoleUpdateRequest(BaseModel):
    role: MembershipRole = Field(description="New role for the member")