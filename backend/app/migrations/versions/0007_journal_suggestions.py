"""Quick-log suggestions on positions: short phrases the LLM drafts from the latest work-journal
notes, offered as pills by the dashboard's work log widget.

Idempotent, like ``0003``: columns that already exist are left alone.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_COLUMNS = [
    sa.Column("journal_suggestions", sa.JSON(), nullable=True),
    sa.Column("journal_suggestions_hash", sa.String(64), nullable=True),
]


def upgrade() -> None:
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("work_history")}
    missing = [column for column in NEW_COLUMNS if column.name not in existing]
    if not missing:
        return
    with op.batch_alter_table("work_history") as batch_op:
        for column in missing:
            batch_op.add_column(column)


def downgrade() -> None:
    with op.batch_alter_table("work_history") as batch_op:
        for column in reversed(NEW_COLUMNS):
            batch_op.drop_column(column.name)
