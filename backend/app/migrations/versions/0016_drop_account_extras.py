"""Drop the invite codes, early-access requests and the users' admin flag and token grant.

They belonged to a hosted deployment, which keeps them in its own migrations now; a
self-hosted install never used them.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("early_access_requests", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_early_access_requests_invite_code_id"))
        batch_op.drop_index(batch_op.f("ix_early_access_requests_email"))
    op.drop_table("early_access_requests")
    with op.batch_alter_table("invite_codes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_invite_codes_used_by_user_id"))
        batch_op.drop_index(batch_op.f("ix_invite_codes_code"))
    op.drop_table("invite_codes")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("llm_tokens_granted")
        batch_op.drop_column("is_admin")


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("is_admin", sa.Boolean(), server_default="0", nullable=False))
        batch_op.add_column(sa.Column("llm_tokens_granted", sa.Integer(), server_default="0", nullable=False))
    op.create_table(
        "invite_codes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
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
    with op.batch_alter_table("invite_codes", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_invite_codes_code"), ["code"], unique=True)
        batch_op.create_index(batch_op.f("ix_invite_codes_used_by_user_id"), ["used_by_user_id"], unique=False)
    op.create_table(
        "early_access_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invite_code_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["invite_code_id"], ["invite_codes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("early_access_requests", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_early_access_requests_email"), ["email"], unique=True)
        batch_op.create_index(batch_op.f("ix_early_access_requests_invite_code_id"), ["invite_code_id"], unique=False)
