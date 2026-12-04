"""Returns API (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import AuthContext, require_permission
from app.core.permissions import Permission
from app.domains.models import ReturnCaseStatus
from app.domains.returns import service
from app.domains.returns.schemas import (
    AssignCaseRequest,
    CaseTransitionRequest,
    CommentCreateRequest,
    ReturnCaseResponse,
    ReviewCaseRequest,
    ReviewerCommentResponse,
    SubmitReturnRequest,
)

router = APIRouter(prefix="/v1/returns", tags=["returns-v1"])


@router.post("", response_model=ReturnCaseResponse, status_code=201)
def submit_return(
    payload: SubmitReturnRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_submit)),
) -> ReturnCaseResponse:
    case = service.submit_return(db, ctx, payload)
    db.commit()
    db.refresh(case)
    return ReturnCaseResponse.model_validate(case)


@router.get("", response_model=list[ReturnCaseResponse])
def list_returns(
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_read)),
    status: ReturnCaseStatus | None = None,
    assigned_to: UUID | None = None,
    exclude_status: list[ReturnCaseStatus] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    review_queue: bool = Query(default=False),
) -> list[ReturnCaseResponse]:
    if review_queue:
        cases = service.list_review_queue(db, limit=limit, offset=offset)
    else:
        cases = service.list_cases_for_ctx(
            db,
            ctx,
            status=status,
            assigned_to=assigned_to,
            exclude_statuses=exclude_status,
            limit=limit,
            offset=offset,
        )
    return [ReturnCaseResponse.model_validate(c) for c in cases]


@router.get("/{case_id}", response_model=ReturnCaseResponse)
def get_return(
    case_id: UUID,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_read)),
) -> ReturnCaseResponse:
    case = service.get_case_for_ctx(db, ctx, case_id)
    return ReturnCaseResponse.model_validate(case)


@router.post("/{case_id}/transition", response_model=ReturnCaseResponse)
def transition_return(
    case_id: UUID,
    payload: CaseTransitionRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_read)),
    system: bool = Query(default=False),
) -> ReturnCaseResponse:
    case = service.transition_case(
        db,
        ctx,
        case_id,
        to_status=payload.to_status,
        version=payload.version,
        system=system,
    )
    db.commit()
    case = service.get_case_for_ctx(db, ctx, case_id)
    return ReturnCaseResponse.model_validate(case)


@router.post("/{case_id}/review", response_model=ReturnCaseResponse)
def review_return(
    case_id: UUID,
    payload: ReviewCaseRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_review)),
) -> ReturnCaseResponse:
    case = service.review_case(db, ctx, case_id, payload)
    db.commit()
    case = service.get_case_for_ctx(db, ctx, case_id)
    return ReturnCaseResponse.model_validate(case)


@router.post("/{case_id}/assign", response_model=ReturnCaseResponse)
def assign_return(
    case_id: UUID,
    payload: AssignCaseRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_assign)),
) -> ReturnCaseResponse:
    case = service.assign_case(db, ctx, case_id, payload)
    db.commit()
    case = service.get_case_for_ctx(db, ctx, case_id)
    return ReturnCaseResponse.model_validate(case)


@router.post("/{case_id}/comments", response_model=ReviewerCommentResponse, status_code=201)
def add_comment(
    case_id: UUID,
    payload: CommentCreateRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.returns_read)),
) -> ReviewerCommentResponse:
    comment = service.add_comment(db, ctx, case_id, payload)
    db.commit()
    return ReviewerCommentResponse.model_validate(comment)