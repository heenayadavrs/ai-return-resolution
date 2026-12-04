"""Fraud signal persistence and computation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.fraud.rules import compute_signals
from app.domains.models import (
    AIAnalysis,
    FraudSignal,
    Order,
    Product,
    ReturnCase,
    ReturnItem,
    Tenant,
)


def _latest_match_score(session: Session, case_id: UUID) -> float | None:
    row = session.execute(
        select(AIAnalysis.calibrated_match, AIAnalysis.match_score)
        .where(AIAnalysis.return_case_id == case_id)
        .order_by(AIAnalysis.created_at.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    calibrated, raw = row
    return calibrated if calibrated is not None else raw


def _customer_return_count(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    window_days: int,
    exclude_case_id: UUID,
) -> int:
    since = datetime.now(timezone.utc) - timedelta(days=window_days)
    stmt = (
        select(func.count())
        .select_from(ReturnCase)
        .where(
            ReturnCase.tenant_id == tenant_id,
            ReturnCase.customer_id == customer_id,
            ReturnCase.created_at >= since,
            ReturnCase.id != exclude_case_id,
        )
    )
    return int(session.execute(stmt).scalar_one())


def _primary_sku_repeat(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    product_id: UUID,
    window_days: int,
) -> int:
    since = datetime.now(timezone.utc) - timedelta(days=window_days)
    stmt = (
        select(func.count())
        .select_from(ReturnCase)
        .join(ReturnItem, ReturnItem.return_case_id == ReturnCase.id)
        .where(
            ReturnCase.tenant_id == tenant_id,
            ReturnCase.customer_id == customer_id,
            ReturnItem.product_id == product_id,
            ReturnCase.created_at >= since,
        )
    )
    return int(session.execute(stmt).scalar_one())


def compute_and_store_signals(session: Session, case: ReturnCase) -> list[FraudSignal]:
    """Replace fraud signals for a case with freshly computed rows."""
    tenant = session.get(Tenant, case.tenant_id)
    settings = tenant.settings if tenant else {}

    order = session.get(Order, case.order_id)
    ordered_at = order.ordered_at if order else None

    window_days = int(settings.get("fraud", {}).get("return_frequency_days", 30))
    return_count = _customer_return_count(
        session,
        tenant_id=case.tenant_id,
        customer_id=case.customer_id,
        window_days=window_days,
        exclude_case_id=case.id,
    )

    product_id: UUID | None = None
    sku: str | None = None
    if case.items:
        product_id = case.items[0].product_id
        product = session.get(Product, product_id)
        sku = product.sku if product else None

    repeat_count = 0
    if product_id is not None:
        repeat_count = _primary_sku_repeat(
            session,
            tenant_id=case.tenant_id,
            customer_id=case.customer_id,
            product_id=product_id,
            window_days=window_days,
        )

    match_score = _latest_match_score(session, case.id)

    drafts = compute_signals(
        tenant_settings=settings,
        customer_return_count_30d=return_count,
        repeated_sku=sku,
        repeated_sku_count=repeat_count,
        ordered_at=ordered_at,
        return_created_at=case.created_at,
        claimed_reason=case.customer_reason,
        catalog_match_score=match_score,
    )

    for existing in list(case.fraud_signals):
        session.delete(existing)
    session.flush()

    stored: list[FraudSignal] = []
    for draft in drafts:
        row = FraudSignal(
            tenant_id=case.tenant_id,
            return_case_id=case.id,
            signal_type=draft.signal_type,
            message=draft.message,
            severity=draft.severity,
            meta=draft.meta,
        )
        session.add(row)
        stored.append(row)
    session.flush()
    return stored