"""Score cache on job evaluations: the job-matching settings the active score was made with,
and the scores of other settings, so switching back to them needs no new OpenRouter call.

Idempotent, like ``0003``: columns that already exist are left alone.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_COLUMNS = [
    sa.Column("settings_key", sa.String(160), nullable=True),
    sa.Column("score_cache", sa.JSON(), nullable=False, server_default="{}"),
]


def upgrade() -> None:
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("job_evaluations")}
    missing = [column for column in NEW_COLUMNS if column.name not in existing]
    if not missing:
        return
    with op.batch_alter_table("job_evaluations") as batch_op:
        for column in missing:
            batch_op.add_column(column)


def downgrade() -> None:
    with op.batch_alter_table("job_evaluations") as batch_op:
        for column in reversed(NEW_COLUMNS):
            batch_op.drop_column(column.name)
