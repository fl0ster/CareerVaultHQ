"""CV themes (``app.tasks.cv.themes``): ``cv_settings.theme``, the theme every CV is typeset in
unless an application's CV edits pick another, and ``generated_cvs.theme``, the one a CV was
typeset in. ``NULL`` in both: the default theme, the layout every CV had before.

Idempotent, like ``0009`` to ``0011``: a column that already exists is left alone.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("cv_settings", "generated_cvs")


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table in TABLES:
        if "theme" not in {column["name"] for column in inspector.get_columns(table)}:
            with op.batch_alter_table(table) as batch_op:
                batch_op.add_column(sa.Column("theme", sa.String(length=32), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("theme")
