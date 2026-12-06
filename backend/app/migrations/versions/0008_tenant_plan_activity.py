"""The managed service's guardrails and KPIs: each tenant's LLM ``plan`` (``app.services.llm_budget``)
and ``activity_days``, the visits per tenant and day (``app.services.kpis``). Both are global:
``tenants`` never had row-level security, and ``activity_days`` holds no personal content.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tenants") as batch_op:
        batch_op.add_column(sa.Column("plan", sa.String(length=16), server_default="free", nullable=False))
    op.create_table(
        "activity_days",
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("sessions", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tenant_id", "day"),
    )
    op.create_index("ix_activity_days_day", "activity_days", ["day"])


def downgrade() -> None:
    op.drop_table("activity_days")
    with op.batch_alter_table("tenants") as batch_op:
        batch_op.drop_column("plan")
