"""Aggregate v1 domain routers."""

from fastapi import APIRouter

from app.domains.audit.router import router as audit_router
from app.domains.auth.router import router as auth_router
from app.domains.fraud.router import router as fraud_router
from app.domains.policies.router import router as policies_router
from app.domains.refunds.router import router as refunds_router
from app.domains.returns.router import router as returns_router
from app.domains.tenants.router import router as tenants_router

v1_router = APIRouter()
v1_router.include_router(auth_router)
v1_router.include_router(returns_router)
v1_router.include_router(policies_router)
v1_router.include_router(fraud_router)
v1_router.include_router(refunds_router)
v1_router.include_router(audit_router)
v1_router.include_router(tenants_router)