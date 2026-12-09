"""The per-user monthly LLM allowance: ``users.llm_allowance_enabled`` and
``users.llm_allowance_usd`` (``app.services.llm_access``). Off for every existing account.

Idempotent, like ``0008``: columns that already exist are left alone.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("users")}
    with op.batch_alter_table("users") as batch_op:
        if "llm_allowance_enabled" not in existing:
            batch_op.add_column(sa.Column("llm_allowance_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "llm_allowance_usd" not in existing:
            batch_op.add_column(sa.Column("llm_allowance_usd", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("llm_allowance_usd")
        batch_op.drop_column("llm_allowance_enabled")
