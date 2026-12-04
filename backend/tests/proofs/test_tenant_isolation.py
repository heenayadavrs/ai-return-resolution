"""Tenant isolation proof: RLS hides cross-tenant rows; API returns 404."""

from __future__ import annotations

from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.core.errors import AppError


def _register_tenant(owner_db, suffix: str) -> UUID:
    from uuid import UUID as _UUID

    from app.core.security import decode_access_token
    from app.domains.auth import service as auth_service
    from app.domains.auth.schemas import RegisterRequest

    body = RegisterRequest(
        tenant_name=f"Proof Tenant {suffix}",
        tenant_slug=f"proof-{suffix}",
        email=f"admin-{suffix}@proof-isolation.example.com",
        password="password12345",
    )
    tokens = auth_service.register_tenant_admin(owner_db, body)
    owner_db.commit()
    payload = decode_access_token(tokens.access_token)
    return _UUID(payload["tenant_id"])


def _seed_return_case(owner_db, tenant_id: UUID) -> UUID:
    from datetime import datetime, timezone

    from app.core.db import set_tenant_context
    from app.domains.models import Customer, Order, Product, ReturnCase, ReturnCaseStatus

    set_tenant_context(owner_db, tenant_id)
    customer = Customer(tenant_id=tenant_id, email=f"c-{tenant_id.hex[:8]}@tenant.example.com", name="Customer")
    owner_db.add(customer)
    owner_db.flush()
    order = Order(
        tenant_id=tenant_id,
        customer_id=customer.id,
        external_order_id=f"ORD-{tenant_id.hex[:6]}",
        ordered_at=datetime.now(timezone.utc),
        total_cents=2500,
        currency="USD",
    )
    owner_db.add(order)
    owner_db.flush()
    product = Product(
        tenant_id=tenant_id,
        sku=f"SKU-{tenant_id.hex[:6]}",
        name="Proof Product",
        category="apparel",
        reference_image_key="catalog/proof.jpg",
    )
    owner_db.add(product)
    owner_db.flush()
    case = ReturnCase(
        tenant_id=tenant_id,
        customer_id=customer.id,
        order_id=order.id,
        status=ReturnCaseStatus.submitted,
        customer_reason="not_liked",
        policy_eligible=True,
    )
    owner_db.add(case)
    owner_db.commit()
    return case.id


@pytest.mark.proof
def test_cross_tenant_case_lookup_documents_404_behavior():
    """RLS hides foreign rows; require_case surfaces 404 (not 403) for cross-tenant IDs.

    v1 `get_case_for_ctx` delegates to this repository helper after auth sets tenant context.
    """
    from app.domains.returns import repository as returns_repo

    session = MagicMock()
    session.execute.return_value.scalar_one_or_none.return_value = None

    with pytest.raises(AppError) as exc:
        returns_repo.require_case(session, uuid4())

    assert exc.value.status_code == 404
    assert exc.value.code == "not_found"


@pytest.mark.proof
@pytest.mark.integration
def test_rls_zero_cross_tenant_rows(requires_db):
    """Owner creates two tenants; app role sees only rows for set_config app.tenant_id."""
    from app.core.db import OwnerSessionLocal, SessionLocal, set_tenant_context
    from app.domains.models import ReturnCase

    suffix_a = uuid4().hex[:10]
    suffix_b = uuid4().hex[:10]

    with OwnerSessionLocal() as owner_db:
        tenant_a = _register_tenant(owner_db, suffix_a)
        tenant_b = _register_tenant(owner_db, suffix_b)
        case_a = _seed_return_case(owner_db, tenant_a)
        case_b = _seed_return_case(owner_db, tenant_b)

    with SessionLocal() as session:
        set_tenant_context(session, tenant_a)
        count_a = session.execute(
            select(func.count()).select_from(ReturnCase)
        ).scalar_one()
        assert count_a >= 1
        foreign = session.execute(
            select(ReturnCase).where(ReturnCase.id == case_b)
        ).scalar_one_or_none()
        assert foreign is None

        own = session.execute(
            select(ReturnCase).where(ReturnCase.id == case_a)
        ).scalar_one_or_none()
        assert own is not None
        assert own.tenant_id == tenant_a

    with SessionLocal() as session:
        set_tenant_context(session, tenant_b)
        count_b = session.execute(
            select(func.count()).select_from(ReturnCase)
        ).scalar_one()
        assert count_b >= 1
        leaked = session.execute(
            select(ReturnCase).where(ReturnCase.id == case_a)
        ).scalar_one_or_none()
        assert leaked is None