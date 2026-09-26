from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models import CustomerReason, Verdict


class ReturnCreate(BaseModel):
    order_id: str = Field(..., min_length=1, max_length=64)
    sku: str = Field(..., min_length=1, max_length=64)
    reason: CustomerReason
    image_base64: str = Field(..., min_length=1)


class ReturnResponse(BaseModel):
    return_id: UUID
    order_id: str
    sku: str
    customer_reason: CustomerReason
    verdict: Verdict
    similarity_score: float
    damage_score: float
    policy_eligible: bool
    rule_id: str
    explanation: str
    reviewer_action: str | None = None
    reviewer_reason: str | None = None
    image_path: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ReviewAction(BaseModel):
    action: Verdict
    reason: str = Field(..., min_length=1, max_length=2000)


class CatalogItemResponse(BaseModel):
    sku: str
    name: str
    category: str
    reference_image_path: str

    model_config = {"from_attributes": True}


class HealthResponse(BaseModel):
    status: str
    database: str
    model_loaded: bool


class VerdictStats(BaseModel):
    verdict: str
    count: int


class DashboardStats(BaseModel):
    total: int
    by_verdict: list[VerdictStats]
    recent: list[ReturnResponse]
