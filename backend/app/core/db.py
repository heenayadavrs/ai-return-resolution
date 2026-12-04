"""SQLAlchemy engine/session with RLS tenant context."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.settings import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    return create_engine(url, pool_pre_ping=True, future=True)


settings = get_settings()
# App traffic uses the non-owner role so FORCE RLS applies.
engine = _make_engine(settings.app_database_url)
owner_engine = _make_engine(settings.owner_url)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
OwnerSessionLocal = sessionmaker(
    bind=owner_engine, autoflush=False, autocommit=False, future=True
)


def set_tenant_context(session: Session, tenant_id: UUID | str | None) -> None:
    """SET LOCAL app.tenant_id for the current transaction (RLS).

    The value is also stored on the session so the next transaction after
    commit still sees the tenant. SET LOCAL does not survive commit, and a
    refresh or follow-up query would otherwise be hidden by row-level security.
    """
    session.info["tenant_id"] = "" if tenant_id is None else str(tenant_id)
    _apply_tenant_context(session, session.info["tenant_id"])


def _apply_tenant_context(session: Session, tenant_id: str) -> None:
    session.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"),
        {"tid": tenant_id},
    )


@event.listens_for(Session, "after_begin")
def _restore_tenant_context(session: Session, _transaction: Any, connection: Any) -> None:
    tenant_id = session.info.get("tenant_id")
    if not tenant_id and "tenant_id" not in session.info:
        return
    connection.execute(
        text("SELECT set_config('app.tenant_id', :tid, true)"),
        {"tid": tenant_id or ""},
    )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope(
    *, tenant_id: UUID | str | None = None, owner: bool = False
) -> Generator[Session, None, None]:
    factory = OwnerSessionLocal if owner else SessionLocal
    db = factory()
    try:
        if tenant_id is not None:
            set_tenant_context(db, tenant_id)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ping_db() -> bool:
    try:
        with owner_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
