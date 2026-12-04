"""Pydantic schemas for the returns API."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domains.models import DecisionOutcome, ReturnCaseStatus


class ReturnItemCreate(BaseModel):
    product_id: UUID
    quantity: int = Field(ge=1, le=99)


class ReturnImageCreate(BaseModel):
    object_key: str
    content_type: str
    size_bytes: int = Field(ge=1)
    sha256: str | None = None


class SubmitReturnRequest(BaseModel):
    order_id: UUID
    customer_reason: str = Field(min_length=1, max_length=4000)
    policy_eligible: bool
    items: list[ReturnItemCreate] = Field(min_length=1)
    images: list[ReturnImageCreate] = Field(default_factory=list)
    priority: int = 0


class CaseTransitionRequest(BaseModel):
    to_status: ReturnCaseStatus
    version: int = Field(ge=1)


class ReviewAction(str, Enum):
    approve = "approve"
    reject = "reject"
    override = "override"


class ReviewCaseRequest(BaseModel):
    action: ReviewAction
    version: int = Field(ge=1)
    comment: str | None = Field(default=None, max_length=8000)
    outcome: DecisionOutcome | None = None
    explanation: str | None = None

    @model_validator(mode="after")
    def validate_override(self) -> ReviewCaseRequest:
        if self.action == ReviewAction.override:
            if not self.comment or not self.comment.strip():
                raise ValueError("comment is required for override")
            if self.outcome is None:
                raise ValueError("outcome is required for override")
            if not self.explanation or not self.explanation.strip():
                raise ValueError("explanation is required for override")
        elif self.action in {ReviewAction.approve, ReviewAction.reject}:
            if self.outcome is not None:
                raise ValueError("outcome is only valid for override")
        return self


class AssignCaseRequest(BaseModel):
    version: int = Field(ge=1)
    assignee_user_id: UUID | None = None


class CommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=8000)


class ReturnCaseListQuery(BaseModel):
    status: ReturnCaseStatus | None = None
    assigned_to: UUID | None = None
    exclude_statuses: list[ReturnCaseStatus] | None = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class ReturnItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    quantity: int


class ReturnImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    object_key: str
    content_type: str
    size_bytes: int
    sha256: str | None
    created_at: datetime


class ReturnCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    customer_id: UUID
    order_id: UUID
    status: ReturnCaseStatus
    version: int
    priority: int
    assigned_to: UUID | None
    customer_reason: str
    policy_eligible: bool
    analysis_unavailable: bool
    created_at: datetime
    updated_at: datetime
    items: list[ReturnItemResponse] = Field(default_factory=list)
    images: list[ReturnImageResponse] = Field(default_factory=list)


class ReviewerCommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_user_id: UUID
    body: str
    created_at: datetime