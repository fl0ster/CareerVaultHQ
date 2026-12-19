"""Give a position a work mode of its own, read from its location where that names one
("Hybrid, Warsaw" becomes hybrid, in Warsaw).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-19
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# As in app.services.career.split_location when this was written.
SEPARATOR = re.compile(r"\s*[,;/|·()]\s*|\s+[-–—]\s+")
MODE_WORDS = (
    ("remote", re.compile(r"(?i)((fully|full|100%)\s+)?remote(ly)?(\s+work)?|home office|zdalnie|praca zdalna")),
    ("hybrid", re.compile(r"(?i)hybrid(\s+work)?|hybrydowo|praca hybrydowa")),
    ("office", re.compile(r"(?i)on[\s-]?site|(in[\s-])?office|stacjonarnie|praca stacjonarna")),
)

work_history = sa.table(
    "work_history",
    sa.column("id", sa.Integer),
    sa.column("kind", sa.String),
    sa.column("location", sa.String),
    sa.column("work_mode", sa.String),
)


def upgrade() -> None:
    with op.batch_alter_table("work_history", schema=None) as batch_op:
        batch_op.add_column(sa.Column("work_mode", sa.String(length=16), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.select(work_history.c.id, work_history.c.location).where(
            work_history.c.kind == "job", work_history.c.location.is_not(None)
        )
    ).all()
    for entry_id, location in rows:
        parts = [part for part in SEPARATOR.split(location) if part]
        modes = [next((mode for mode, words in MODE_WORDS if words.fullmatch(part)), None) for part in parts]
        named = [mode for mode in modes if mode]
        if len(named) != 1:
            continue
        rest = ", ".join(part for part, mode in zip(parts, modes, strict=True) if not mode)
        connection.execute(
            work_history.update().where(work_history.c.id == entry_id).values(work_mode=named[0], location=rest or None)
        )


def downgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(work_history.c.id, work_history.c.work_mode, work_history.c.location).where(
            work_history.c.work_mode.is_not(None)
        )
    ).all()
    for entry_id, work_mode, location in rows:
        text = ", ".join(filter(None, (work_mode.capitalize(), location)))[:256]
        connection.execute(work_history.update().where(work_history.c.id == entry_id).values(location=text))
    with op.batch_alter_table("work_history", schema=None) as batch_op:
        batch_op.drop_column("work_mode")
