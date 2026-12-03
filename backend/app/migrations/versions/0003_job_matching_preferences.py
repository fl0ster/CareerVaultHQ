"""Job-matching preferences: the career-growth slider and accepted work modes.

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


def upgrade() -> None:
    with op.batch_alter_table("candidate_details") as batch_op:
        batch_op.add_column(sa.Column("growth_reach", sa.Integer(), nullable=False, server_default="2"))
        batch_op.add_column(
            sa.Column("work_modes", sa.JSON(), nullable=False, server_default='["remote", "hybrid", "office"]')
        )
    with op.batch_alter_table("job_evaluations") as batch_op:
        batch_op.add_column(sa.Column("growth_reach", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("work_mode_excluded", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("job_evaluations") as batch_op:
        batch_op.drop_column("work_mode_excluded")
        batch_op.drop_column("growth_reach")
    with op.batch_alter_table("candidate_details") as batch_op:
        batch_op.drop_column("work_modes")
        batch_op.drop_column("growth_reach")
