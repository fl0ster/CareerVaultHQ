"""Interview prep sheets: ``application_events.prep_sheet``, the LLM-made prep sheet of a
planned interview round (``NULL``: never made).

Idempotent, like ``0009`` to ``0014``: a column that already exists is left alone.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "prep_sheet" not in {c["name"] for c in inspector.get_columns("application_events")}:
        with op.batch_alter_table("application_events") as batch_op:
            batch_op.add_column(sa.Column("prep_sheet", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("application_events") as batch_op:
        batch_op.drop_column("prep_sheet")
