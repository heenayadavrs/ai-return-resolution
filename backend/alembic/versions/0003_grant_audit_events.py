"""Grant arr_app access to tenant_audit_events.

Revision ID: 0003_grant_audit_events
Revises: 0002_tenant_audit_events
Create Date: 2026-12-04

The initial grant ran before this table existed, so the API role could not
read the audit log.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_grant_audit_events"
down_revision: Union[str, None] = "0002_tenant_audit_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE tenant_audit_events TO arr_app"
        )
    )


def downgrade() -> None:
    op.execute(sa.text("REVOKE ALL ON TABLE tenant_audit_events FROM arr_app"))
