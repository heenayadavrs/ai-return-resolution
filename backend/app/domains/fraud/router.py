"""Fraud signal HTTP routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthContext, require_permission
from app.core.permissions import Permission, Role
from app.domains.fraud import service as fraud_service
from app.domains.returns import repository as returns_repo

router = APIRouter(tags=["fraud"])


class FraudSignalResponse(BaseModel):
    id: UUID
    signal_type: str
    message: str
    severity: str
    meta: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get(
    "/v1/returns/{return_case_id}/fraud-signals",
    response_model=list[FraudSignalResponse],
)
def list_fraud_signals(
    return_case_id: UUID,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.fraud_read)),
) -> list[FraudSignalResponse]:
    customer_filter = ctx.customer_id if ctx.role == Role.customer else None
    case = returns_repo.require_case(db, return_case_id, customer_id=customer_filter)
    signals = fraud_service.compute_and_store_signals(db, case)
    db.commit()
    return [FraudSignalResponse.model_validate(s) for s in signals]