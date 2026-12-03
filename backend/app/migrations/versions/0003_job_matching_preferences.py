"""Job-matching preferences: the career-growth slider and accepted work modes.

Idempotent, like ``0002``: columns that already exist are left alone.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_COLUMNS = {
    "candidate_details": [
        sa.Column("growth_reach", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("work_modes", sa.JSON(), nullable=False, server_default='["remote", "hybrid", "office"]'),
    ],
    "job_evaluations": [
        sa.Column("growth_reach", sa.Integer(), nullable=True),
        sa.Column("work_mode_excluded", sa.Boolean(), nullable=False, server_default="0"),
    ],
}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table, columns in NEW_COLUMNS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        missing = [column for column in columns if column.name not in existing]
        if not missing:
            continue
        with op.batch_alter_table(table) as batch_op:
            for column in missing:
                batch_op.add_column(column)


def downgrade() -> None:
    for table, columns in reversed(NEW_COLUMNS.items()):
        with op.batch_alter_table(table) as batch_op:
            for column in reversed(columns):
                batch_op.drop_column(column.name)
