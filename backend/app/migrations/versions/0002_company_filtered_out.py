"""Companies can be filtered out of the jobs inbox ("To decide").

Idempotent: a database the pre-Alembic ``init_db`` patched from the models may already have
the column while being stamped at the baseline.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("companies")}
    if "filtered_out" in columns:
        return
    with op.batch_alter_table("companies") as batch_op:
        batch_op.add_column(sa.Column("filtered_out", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("companies") as batch_op:
        batch_op.drop_column("filtered_out")
