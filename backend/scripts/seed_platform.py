#!/usr/bin/env python3
"""Seed a demo tenant, users, product, published policy, and a customer order."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.db import OwnerSessionLocal, set_tenant_context
from app.core.security import hash_password
from app.domains.auth import repository as auth_repo
from app.domains.auth.schemas import RegisterRequest
from app.domains.auth.service import register_tenant_admin
from app.domains.models import Customer, Membership, MembershipRole, Order, Product, User
from app.domains.policies import repository as policy_repo
from app.domains.policies.evaluator import default_policy_document
from jose import jwt

from app.core.settings import get_settings


def _tenant_id_from_access(token: str) -> tuple[UUID, UUID]:
    settings = get_settings()
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    return UUID(payload["tenant_id"]), UUID(payload["sub"])


def ensure_demo_customer_order(db) -> None:
    """Link the demo customer user to a customer profile and one order.

    Return submission requires both. Safe to run again on an existing tenant.
    """
    from sqlalchemy import select

    user = db.execute(select(User).where(User.email == "customer@demo.example.com")).scalar_one_or_none()
    if user is None:
        print("Demo customer user missing; skip order fixture.")
        return
    membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one()
    set_tenant_context(db, membership.tenant_id)

    customer = db.execute(select(Customer).where(Customer.user_id == user.id)).scalar_one_or_none()
    if customer is None:
        customer = Customer(
            tenant_id=membership.tenant_id,
            user_id=user.id,
            email=user.email,
            name="Demo Customer",
        )
        db.add(customer)
        db.flush()

    order = db.execute(
        select(Order).where(
            Order.tenant_id == membership.tenant_id,
            Order.external_order_id == "DEMO-10482",
        )
    ).scalars().first()
    if order is None:
        order = Order(
            tenant_id=membership.tenant_id,
            customer_id=customer.id,
            external_order_id="DEMO-10482",
            ordered_at=datetime.now(timezone.utc),
            total_cents=4800,
            currency="USD",
        )
        db.add(order)
        db.flush()

    product = db.execute(
        select(Product).where(Product.tenant_id == membership.tenant_id, Product.sku == "BAG-331")
    ).scalar_one_or_none()
    if product is not None and product.embedding is None:
        # Unit vector so local fake-vision analysis can run without CLIP.
        product.embedding = [1.0] + [0.0] * 511
    print(f"  customer_id={customer.id}")
    print(f"  order_id={order.id} external=DEMO-10482")
    if product is not None:
        print(f"  product_id={product.id} sku={product.sku}")
        print(f"  Set NEXT_PUBLIC_DEMO_PRODUCT_ID={product.id}")


def main() -> None:
    db = OwnerSessionLocal()
    try:
        existing = auth_repo.get_user_by_email(db, "admin@demo.example.com")
        if existing:
            print("Demo tenant already seeded (admin@demo.example.com).")
            ensure_demo_customer_order(db)
            db.commit()
            return

        tokens = register_tenant_admin(
            db,
            RegisterRequest(
                tenant_name="Demo Merchant",
                tenant_slug="demo",
                email="admin@demo.example.com",
                password="demo-admin-pass",
                role=MembershipRole.admin,
            ),
        )
        tenant_id, admin_id = _tenant_id_from_access(tokens.access_token)
        set_tenant_context(db, tenant_id)

        for email, password, role in (
            ("reviewer@demo.example.com", "demo-reviewer-pass", MembershipRole.reviewer),
            ("customer@demo.example.com", "demo-customer-pass", MembershipRole.customer),
        ):
            user = auth_repo.create_user(
                db, email=email, password_hash=hash_password(password)
            )
            auth_repo.create_membership(
                db, tenant_id=tenant_id, user_id=user.id, role=role
            )

        product = Product(
            tenant_id=tenant_id,
            sku="BAG-331",
            name="Canvas Tote Bag",
            category="bags",
            reference_image_key="catalog/BAG-331.jpg",
        )
        db.add(product)
        db.flush()

        defaults = default_policy_document()
        policy = policy_repo.create_policy(
            db, tenant_id=tenant_id, name="Default return policy"
        )
        version = policy_repo.create_draft_version(
            db,
            tenant_id=tenant_id,
            policy_id=policy.id,
            rules=defaults.get("rules", {}),
            thresholds=defaults.get(
                "thresholds",
                {"match_threshold": 0.75, "damage_threshold": 0.60},
            ),
        )
        policy_repo.publish_version(db, version, publisher_id=admin_id)
        ensure_demo_customer_order(db)
        db.commit()

        print("Seeded demo tenant slug=demo")
        print("  admin@demo.example.com / demo-admin-pass")
        print("  reviewer@demo.example.com / demo-reviewer-pass")
        print("  customer@demo.example.com / demo-customer-pass")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
