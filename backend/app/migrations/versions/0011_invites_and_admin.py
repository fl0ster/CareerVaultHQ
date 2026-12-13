"""The managed service's admin console: ``users.is_admin``, ``users.llm_tokens_granted`` (the
lifetime LLM token allowance), ``invite_codes`` and ``early_access_requests``
(``app.services.admin``). Existing accounts start with no admin rights and no tokens: an
administrator grants them.

Idempotent, like ``0009`` and ``0010``: what already exists is left alone. Neither new table is
tenant-scoped, so neither gets row-level security.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {column["name"] for column in inspector.get_columns("users")}
    with op.batch_alter_table("users") as batch_op:
        if "is_admin" not in existing:
            batch_op.add_column(sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "llm_tokens_granted" not in existing:
            batch_op.add_column(sa.Column("llm_tokens_granted", sa.Integer(), nullable=False, server_default="0"))

    if not inspector.has_table("invite_codes"):
        op.create_table(
            "invite_codes",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False),
            sa.Column("token_allowance", sa.Integer(), nullable=False),
            sa.Column("note", sa.String(length=256), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_by", sa.String(length=64), nullable=True),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("used_by_user_id", sa.Integer(), nullable=True),
            sa.Column("used_by_username", sa.String(length=64), nullable=True),
            sa.ForeignKeyConstraint(["used_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_invite_codes_code", "invite_codes", ["code"], unique=True)
        op.create_index("ix_invite_codes_used_by_user_id", "invite_codes", ["used_by_user_id"])

    if not inspector.has_table("early_access_requests"):
        op.create_table(
            "early_access_requests",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=254), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("invite_code_id", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["invite_code_id"], ["invite_codes.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_early_access_requests_email", "early_access_requests", ["email"], unique=True)
        op.create_index("ix_early_access_requests_invite_code_id", "early_access_requests", ["invite_code_id"])


def downgrade() -> None:
    op.drop_table("early_access_requests")
    op.drop_table("invite_codes")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("llm_tokens_granted")
        batch_op.drop_column("is_admin")
