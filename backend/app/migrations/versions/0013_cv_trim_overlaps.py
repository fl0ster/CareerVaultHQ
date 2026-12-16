"""``cv_settings.trim_overlaps``: whether the CV timeline trims or drops overlapping roles
(``app.tasks.cv.history``). On for every existing row, the behaviour CVs had before.

Idempotent, like ``0009`` to ``0012``: a column that already exists is left alone.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "trim_overlaps" not in {column["name"] for column in inspector.get_columns("cv_settings")}:
        with op.batch_alter_table("cv_settings") as batch_op:
            batch_op.add_column(sa.Column("trim_overlaps", sa.Boolean(), server_default="1", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("cv_settings") as batch_op:
        batch_op.drop_column("trim_overlaps")
