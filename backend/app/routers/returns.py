from __future__ import annotations

import logging
from pathlib import Path
from uuid import UUID

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import load_thresholds
from app.db import get_db
from app.decision import decide
from app.images import decode_and_store_image
from app.models import AuditEvent, CatalogItem, CustomerReason, ReturnCase, Verdict
from app.policy import check_policy_eligible
from app.schemas import (
    DashboardStats,
    ReturnCreate,
    ReturnResponse,
    ReviewAction,
    VerdictStats,
)
from app.scoring import catalog_match_score, damage_likelihood

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["returns"])


def _to_response(row: ReturnCase) -> ReturnResponse:
    return ReturnResponse(
        return_id=row.id,
        order_id=row.order_id,
        sku=row.sku,
        customer_reason=row.customer_reason,
        verdict=row.verdict,
        similarity_score=row.similarity_score,
        damage_score=row.damage_score,
        policy_eligible=row.policy_eligible,
        rule_id=row.rule_id,
        explanation=row.explanation,
        reviewer_action=row.reviewer_action,
        reviewer_reason=row.reviewer_reason,
        image_path=row.image_path,
        created_at=row.created_at,
    )


@router.post("/returns", response_model=ReturnResponse)
def create_return(payload: ReturnCreate, db: Session = Depends(get_db)) -> ReturnResponse:
    catalog = db.get(CatalogItem, payload.sku)
    if catalog is None:
        raise HTTPException(status_code=404, detail=f"Unknown SKU: {payload.sku}")
    if catalog.reference_embedding is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog embedding missing; run seed script first",
        )

    image_path = decode_and_store_image(payload.image_base64)
    # Never log raw base64 — only hashed filename.
    logger.info("Stored evidence image %s for order %s", image_path.name, payload.order_id)

    ref_emb = np.asarray(catalog.reference_embedding, dtype=np.float32)
    similarity = catalog_match_score(image_path, ref_emb)
    damage = damage_likelihood(image_path)
    policy_eligible = check_policy_eligible()

    thresholds = load_thresholds()
    decision = decide(
        reason=payload.reason,
        similarity=similarity,
        damage=damage,
        policy_eligible=policy_eligible,
        match_threshold=float(thresholds["match_threshold"]),
        damage_threshold=float(thresholds["damage_threshold"]),
    )

    row = ReturnCase(
        order_id=payload.order_id,
        sku=payload.sku,
        customer_reason=payload.reason,
        image_path=str(image_path),
        policy_eligible=policy_eligible,
        similarity_score=round(similarity, 4),
        damage_score=round(damage, 4),
        verdict=decision.verdict,
        rule_id=decision.rule_id,
        explanation=decision.explanation,
    )
    db.add(row)
    db.flush()
    db.add(
        AuditEvent(
            return_id=row.id,
            event_type="resolution",
            payload={
                "verdict": decision.verdict.value,
                "rule_id": decision.rule_id,
                "similarity_score": row.similarity_score,
                "damage_score": row.damage_score,
                "policy_eligible": policy_eligible,
                "image_id": Path(image_path).name,
            },
        )
    )
    db.commit()
    db.refresh(row)
    return _to_response(row)


@router.get("/returns", response_model=list[ReturnResponse])
def list_returns(
    verdict: Verdict | None = None,
    reason: CustomerReason | None = None,
    include_auto_approved: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[ReturnResponse]:
    stmt = select(ReturnCase).order_by(ReturnCase.created_at.desc()).limit(limit)
    if verdict is not None:
        stmt = stmt.where(ReturnCase.verdict == verdict)
    elif not include_auto_approved:
        stmt = stmt.where(ReturnCase.verdict != Verdict.auto_approved)
    if reason is not None:
        stmt = stmt.where(ReturnCase.customer_reason == reason)
    rows = db.scalars(stmt).all()
    return [_to_response(r) for r in rows]


@router.get("/returns/{return_id}", response_model=ReturnResponse)
def get_return(return_id: UUID, db: Session = Depends(get_db)) -> ReturnResponse:
    row = db.get(ReturnCase, return_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Return not found")
    return _to_response(row)


@router.post("/returns/{return_id}/review", response_model=ReturnResponse)
def review_return(
    return_id: UUID,
    payload: ReviewAction,
    db: Session = Depends(get_db),
) -> ReturnResponse:
    row = db.get(ReturnCase, return_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Return not found")
    if not payload.reason.strip():
        raise HTTPException(status_code=400, detail="Reviewer reason is required")

    previous = row.verdict.value
    row.verdict = payload.action
    row.reviewer_action = payload.action.value
    row.reviewer_reason = payload.reason.strip()
    db.add(
        AuditEvent(
            return_id=row.id,
            event_type="reviewer_override",
            payload={
                "previous_verdict": previous,
                "new_verdict": payload.action.value,
                "reason": row.reviewer_reason,
            },
        )
    )
    db.commit()
    db.refresh(row)
    return _to_response(row)


@router.get("/catalog", response_model=list)
def list_catalog(db: Session = Depends(get_db)):
    from app.schemas import CatalogItemResponse

    rows = db.scalars(select(CatalogItem).order_by(CatalogItem.sku)).all()
    return [CatalogItemResponse.model_validate(r) for r in rows]


@router.get("/seller-signals")
def seller_quality_signals(db: Session = Depends(get_db)):
    """
    Operational signal only — aggregate seller-fault cases by SKU.
    Not an automated penalty system.
    """
    rows = db.execute(
        select(
            ReturnCase.sku,
            ReturnCase.customer_reason,
            func.count().label("count"),
        )
        .where(ReturnCase.verdict == Verdict.seller_fault)
        .group_by(ReturnCase.sku, ReturnCase.customer_reason)
        .order_by(func.count().desc())
    ).all()
    return [
        {
            "sku": sku,
            "customer_reason": reason.value if hasattr(reason, "value") else str(reason),
            "seller_fault_count": count,
        }
        for sku, reason, count in rows
    ]


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db)) -> DashboardStats:
    counts = db.execute(
        select(ReturnCase.verdict, func.count()).group_by(ReturnCase.verdict)
    ).all()
    by_verdict = [
        VerdictStats(verdict=v.value if hasattr(v, "value") else str(v), count=c)
        for v, c in counts
    ]
    total = sum(s.count for s in by_verdict)
    recent = db.scalars(
        select(ReturnCase).order_by(ReturnCase.created_at.desc()).limit(10)
    ).all()
    return DashboardStats(
        total=total,
        by_verdict=by_verdict,
        recent=[_to_response(r) for r in recent],
    )
