"""Shared pytest fixtures for backend tests."""

from __future__ import annotations

import os

import pytest

# Default test-friendly settings before app modules read env.
os.environ.setdefault("USE_FAKE_VISION", "true")
os.environ.setdefault("METRICS_ENABLED", "false")
os.environ.setdefault("OTEL_ENABLED", "false")


@pytest.fixture(scope="session")
def db_available() -> bool:
    """True when Postgres is up and Alembic migrations have been applied."""
    try:
        from sqlalchemy import text

        from app.core.db import owner_engine, ping_db
    except Exception:
        return False

    if not ping_db():
        return False
    try:
        with owner_engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM alembic_version LIMIT 1"))
        return True
    except Exception:
        return False


@pytest.fixture
def requires_db(db_available: bool):
    if not db_available:
        pytest.skip("PostgreSQL with migrations not available")


@pytest.fixture
def use_fake_vision(monkeypatch):
    monkeypatch.setenv("USE_FAKE_VISION", "true")
    from app.core.settings import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()