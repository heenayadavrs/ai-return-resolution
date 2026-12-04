"""Refund HTTP routes (/v1/refunds)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthContext, require_permission
from app.core.errors import AppError
from app.core.permissions import Permission
from app.domains.refunds import service
from app.domains.refunds.schemas import RefundCreateRequest, RefundResponse

router = APIRouter(prefix="/v1/refunds", tags=["refunds"])


@router.post("", response_model=RefundResponse, status_code=201)
def create_refund(
    body: RefundCreateRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.refunds_create)),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RefundResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise AppError("validation_error", "Idempotency-Key header is required", 422)
    refund = service.create_refund(
        db,
        ctx,
        body,
        idempotency_key=idempotency_key.strip(),
    )
    db.commit()
    db.refresh(refund)
    return RefundResponse.model_validate(refund)