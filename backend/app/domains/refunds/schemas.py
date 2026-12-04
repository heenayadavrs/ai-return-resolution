"""Refund API schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.models import RefundStatus


class RefundCreateRequest(BaseModel):
    return_case_id: UUID
    amount_cents: int = Field(ge=1)
    currency: str = Field(min_length=3, max_length=3)


class RefundResponse(BaseModel):
    id: UUID
    return_case_id: UUID
    amount_cents: int
    currency: str
    status: RefundStatus
    gateway_ref: str | None
    idempotency_key: str
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}