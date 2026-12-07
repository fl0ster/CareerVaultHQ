"""The serverless managed service (docs/managed-aws.md) runs without Redis: its background jobs
live in ``background_jobs`` (tenant-scoped, with row-level security like every per-user table),
its throttles and rate limits in ``marks`` (global; the keys carry the tenant).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "tenant_id = current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.create_table(
        "marks",
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_marks_expires_at", "marks", ["expires_at"])
    op.create_table(
        "background_jobs",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("func", sa.String(length=255), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("timeout", sa.Integer(), nullable=False),
        sa.Column("result_ttl", sa.Integer(), nullable=True),
        sa.Column("failure_ttl", sa.Integer(), nullable=True),
        sa.Column("enqueued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.LargeBinary(), nullable=True),
        sa.Column("exc_string", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])
    op.create_index("ix_background_jobs_expires_at", "background_jobs", ["expires_at"])
    op.create_index("ix_background_jobs_tenant_id", "background_jobs", ["tenant_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE background_jobs ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE background_jobs FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON background_jobs USING ({POLICY}) WITH CHECK ({POLICY})")


def downgrade() -> None:
    op.drop_table("background_jobs")
    op.drop_table("marks")
