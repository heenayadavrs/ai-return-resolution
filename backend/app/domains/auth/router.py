"""Auth HTTP routes (/v1/auth)."""

from __future__ import annotations

from collections.abc import Generator
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import OwnerSessionLocal
from app.core.deps import AuthContext, get_auth_context
from app.domains.auth import service as auth_service
from app.domains.auth.schemas import (
    LoginRequest,
    MeResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def get_owner_db() -> Generator[Session, None, None]:
    db = OwnerSessionLocal()
    try:
        yield db
    finally:
        db.close()


OwnerDb = Annotated[Session, Depends(get_owner_db)]


@router.post("/register", response_model=TokenResponse)
def register(body: RegisterRequest, db: OwnerDb) -> TokenResponse:
    return auth_service.register_tenant_admin(db, body)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: OwnerDb) -> TokenResponse:
    return auth_service.login(
        db,
        email=str(body.email),
        password=body.password,
        tenant_slug=body.tenant_slug,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(body: RefreshRequest, db: OwnerDb) -> TokenResponse:
    return auth_service.refresh(db, body.refresh_token)


@router.post("/logout", status_code=204)
def logout(body: RefreshRequest, db: OwnerDb) -> None:
    auth_service.logout(db, body.refresh_token)


@router.get("/me", response_model=MeResponse)
def me(ctx: AuthContext = Depends(get_auth_context)) -> MeResponse:
    return MeResponse(
        user_id=ctx.user_id,
        email=ctx.email,
        tenant_id=ctx.tenant_id,
        role=ctx.role.value,
        customer_id=ctx.customer_id,
    )