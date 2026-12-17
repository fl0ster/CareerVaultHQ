"""CV photo: ``cv_settings.photo``, whether CVs print the profile picture (off by default),
and ``generated_cvs.photo``, whether a CV was typeset with it (``NULL``: CVs from before).

Idempotent, like ``0009`` to ``0013``: a column that already exists is left alone.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = {
    "cv_settings": sa.Column("photo", sa.Boolean(), nullable=False, server_default=sa.false()),
    "generated_cvs": sa.Column("photo", sa.Boolean(), nullable=True),
}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table, column in COLUMNS.items():
        if "photo" not in {c["name"] for c in inspector.get_columns(table)}:
            with op.batch_alter_table(table) as batch_op:
                batch_op.add_column(column)


def downgrade() -> None:
    for table in COLUMNS:
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("photo")
