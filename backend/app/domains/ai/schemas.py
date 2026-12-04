"""Pydantic schemas for AI / uploads API."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EvidenceItemResponse(BaseModel):
    image_id: UUID | None = None
    region_or_note: str
    rationale: str


class AIAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    return_case_id: UUID
    idempotency_key: str
    match_score: float | None
    damage_score: float | None
    quality_ok: bool | None
    calibrated_match: float | None
    calibrated_damage: float | None
    evidence: dict[str, Any]
    model_name: str
    prompt_version: str
    raw: dict[str, Any]
    created_at: datetime


class DecisionReplayResponse(BaseModel):
    decision_id: UUID
    replay_match: bool


class PresignUploadRequest(BaseModel):
    content_type: str
    size_bytes: int = Field(ge=1)


class PresignUploadResponse(BaseModel):
    url: str
    object_key: str
    headers: dict[str, str]


class CompleteUploadRequest(BaseModel):
    object_key: str


class CompleteUploadResponse(BaseModel):
    object_key: str
    content_type: str
    valid: bool = True