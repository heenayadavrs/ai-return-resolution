"""AI analyses and replay routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthContext, require_permission
from app.core.errors import AppError
from app.core.permissions import Permission
from app.domains.ai import service as ai_service
from app.domains.ai.schemas import (
    AIAnalysisResponse,
    CompleteUploadRequest,
    CompleteUploadResponse,
    DecisionReplayResponse,
    PresignUploadRequest,
    PresignUploadResponse,
)
from app.domains.models import AIAnalysis
from app.domains.returns import uploads as upload_handlers

router = APIRouter(tags=["ai"])

ai_router = APIRouter(prefix="/v1/ai", tags=["ai"])
uploads_router = APIRouter(prefix="/v1/uploads", tags=["uploads"])


@ai_router.get("/analyses/{analysis_id}", response_model=AIAnalysisResponse)
def get_analysis(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_read)),
) -> AIAnalysisResponse:
    row = db.get(AIAnalysis, analysis_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise AppError("not_found", "Analysis not found", 404)
    return AIAnalysisResponse.model_validate(row)


@router.post("/v1/decisions/{decision_id}/replay", response_model=DecisionReplayResponse)
def replay_decision(
    decision_id: UUID,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_read)),
) -> DecisionReplayResponse:
    from app.domains.models import Decision

    decision = db.get(Decision, decision_id)
    if decision is None or decision.tenant_id != ctx.tenant_id:
        raise AppError("not_found", "Decision not found", 404)
    match = ai_service.replay_decision_from_snapshot(db, decision_id)
    return DecisionReplayResponse(decision_id=decision_id, replay_match=match)


@uploads_router.post("/presign", response_model=PresignUploadResponse)
def presign(
    payload: PresignUploadRequest,
    ctx: AuthContext = Depends(require_permission(Permission.returns_submit)),
) -> PresignUploadResponse:
    return upload_handlers.presign_upload(ctx, payload)


@uploads_router.post("/complete", response_model=CompleteUploadResponse)
def complete(
    payload: CompleteUploadRequest,
    ctx: AuthContext = Depends(require_permission(Permission.returns_submit)),
) -> CompleteUploadResponse:
    return upload_handlers.complete_upload(ctx, payload)


@uploads_router.put("/local/{object_key:path}")
async def local_put(
    object_key: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission(Permission.returns_submit)),
) -> dict:
    """Receive bytes for local-storage 'presigned' uploads."""
    from app.core.settings import get_settings
    from app.domains.ai.storage import put_bytes

    settings = get_settings()
    prefix = f"tenants/{ctx.tenant_id}/"
    if not object_key.startswith(prefix):
        raise AppError("forbidden", "Object key not in tenant scope", 403)
    body = await request.body()
    if len(body) > settings.upload_max_bytes:
        raise AppError("validation_error", "File exceeds upload limit", 422)
    content_type = request.headers.get("content-type", "image/jpeg")
    put_bytes(object_key, body, content_type)
    return {"object_key": object_key, "bytes": len(body)}


router.include_router(ai_router)
router.include_router(uploads_router)