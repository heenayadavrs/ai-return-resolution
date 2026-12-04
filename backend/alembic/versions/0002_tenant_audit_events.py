"""Add tenant_audit_events table with RLS.

Revision ID: 0002_tenant_audit_events
Revises: 0001_initial_schema
Create Date: 2025-12-04

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_tenant_audit_events"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tenant_audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resource_type", sa.String(64), nullable=True),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_tenant_audit_events_tenant_id", "tenant_audit_events", ["tenant_id"])
    op.create_index("ix_tenant_audit_events_event_type", "tenant_audit_events", ["event_type"])
    op.create_index("ix_tenant_audit_events_created_at", "tenant_audit_events", ["created_at"])

    op.execute(sa.text('ALTER TABLE "tenant_audit_events" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text('ALTER TABLE "tenant_audit_events" FORCE ROW LEVEL SECURITY'))
    op.execute(
        sa.text(
            """
            CREATE POLICY tenant_isolation ON "tenant_audit_events"
            FOR ALL
            USING (tenant_id::text = current_setting('app.tenant_id', true))
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text('DROP POLICY IF EXISTS tenant_isolation ON "tenant_audit_events"'))
    op.drop_index("ix_tenant_audit_events_created_at", table_name="tenant_audit_events")
    op.drop_index("ix_tenant_audit_events_event_type", table_name="tenant_audit_events")
    op.drop_index("ix_tenant_audit_events_tenant_id", table_name="tenant_audit_events")
    op.drop_table("tenant_audit_events")