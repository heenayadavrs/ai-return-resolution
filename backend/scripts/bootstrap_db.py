#!/usr/bin/env python3
"""Run Alembic migrations against the owner DB URL and ensure arr_app exists."""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.settings import get_settings


def ensure_arr_app_role(owner_url: str, password: str) -> None:
    engine = create_engine(owner_url, isolation_level="AUTOCOMMIT")
    safe_password = password.replace("'", "''")
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'arr_app'")
        ).scalar()
        if not exists:
            conn.execute(
                text(f"CREATE ROLE arr_app LOGIN PASSWORD '{safe_password}'")
            )


def main() -> None:
    settings = get_settings()
    owner_url = settings.owner_url
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", owner_url)

    ensure_arr_app_role(owner_url, settings.database_app_password)
    command.upgrade(alembic_cfg, "head")
    print("Database migrated to head.")


if __name__ == "__main__":
    main()