"""Audit API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class AuditEventResponse(BaseModel):
    id: UUID
    event_type: str
    actor_user_id: UUID | None
    resource_type: str | None
    resource_id: UUID | None
    payload: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}