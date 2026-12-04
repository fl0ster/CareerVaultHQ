"""Tenants: a ``tenant_id`` on every table, natural keys unique per tenant, and on Postgres
row-level security.

Existing rows become the ``default`` tenant's (the self-hosted install keeps working as is).
On Postgres each table gets a ``tenant_isolation`` policy, forced on the table owner too:
rows are visible and writable only while ``app.tenant_id`` (set per transaction by
``app.tenancy``) names their tenant. Without it a session sees nothing, so a later data
migration has to ``set_config('app.tenant_id', ...)`` for each tenant it touches.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04
"""

import warnings
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "application_events",
    "application_statuses",
    "applications",
    "candidate_details",
    "candidate_profiles",
    "companies",
    "cv_settings",
    "feed_state",
    "generated_cvs",
    "gmail_interview_mails",
    "gmail_monitor_settings",
    "gmail_processed_mails",
    "job_decisions",
    "job_evaluation_failures",
    "job_evaluations",
    "job_parse_results",
    "jobs",
    "openrouter_usage",
    "pending_job_parse_runs",
    "scrape_runs",
    "scrape_sources",
    "support_prompt",
    "work_history",
    "work_journal_entries",
    "work_journal_months",
)
SINGLE_ROW = ("cv_settings", "gmail_monitor_settings", "support_prompt")
"""One row per tenant: ``tenant_id`` is unique."""
TENANT_KEYED = ("companies", "feed_state")
"""``tenant_id`` is part of the primary key (so needs no index of its own)."""
NATURAL_KEYS = {
    # table: (old unique index, new unique index, column)
    "scrape_sources": ("ix_scrape_sources_key", "uq_scrape_sources_tenant_key", "key"),
    "jobs": ("ix_jobs_link", "uq_jobs_tenant_link", "link"),
    "application_statuses": ("ix_application_statuses_key", "uq_application_statuses_tenant_key", "key"),
    "gmail_processed_mails": (
        "ix_gmail_processed_mails_message_id",
        "uq_gmail_processed_mails_tenant_message",
        "message_id",
    ),
    "gmail_interview_mails": (
        "ix_gmail_interview_mails_message_id",
        "uq_gmail_interview_mails_tenant_message",
        "message_id",
    ),
}
USAGE_BUCKET = ["hour", "source", "kind", "model", "status"]
POLICY = "tenant_id = current_setting('app.tenant_id', true)"
# The foreign key the baseline created without a name on SQLite, addressable through this.
SQLITE_FK_NAMES = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}


def upgrade() -> None:
    pg = op.get_bind().dialect.name == "postgresql"
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for table in TABLES:
        # The server default fills in the existing rows.
        op.add_column(table, sa.Column("tenant_id", sa.String(length=64), nullable=False, server_default="default"))
        if table not in TENANT_KEYED:
            op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"], unique=table in SINGLE_ROW)

    for table, (old, new, column) in NATURAL_KEYS.items():
        op.drop_index(old, table_name=table)
        op.create_index(new, table, ["tenant_id", column], unique=True)
    with op.batch_alter_table("openrouter_usage") as batch_op:
        batch_op.drop_constraint("uq_openrouter_usage_bucket", type_="unique")
        batch_op.create_unique_constraint("uq_openrouter_usage_bucket", ["tenant_id", *USAGE_BUCKET])

    _tenant_keys(pg)

    if pg:
        for table in TABLES:
            op.alter_column(table, "tenant_id", server_default=None)  # no silent default tenant
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({POLICY}) WITH CHECK ({POLICY})")


def _tenant_keys(pg: bool) -> None:
    """Companies and feed cursors are keyed by (tenant, id); job_parse_results points at its
    company within its tenant (no ON DELETE: SET NULL would null its tenant_id too)."""
    if pg:
        op.drop_constraint("job_parse_results_company_id_fkey", "job_parse_results", type_="foreignkey")
        for table, column in (("companies", "id"), ("feed_state", "stream")):
            op.drop_constraint(f"{table}_pkey", table, type_="primary")
            op.create_primary_key(f"{table}_pkey", table, ["tenant_id", column])
    else:
        for table, column in (("companies", "id"), ("feed_state", "stream")):
            with warnings.catch_warnings(), op.batch_alter_table(table, recreate="always") as batch_op:
                # The rebuilt table replacing the reflected primary key is the point here.
                warnings.filterwarnings("ignore", "Table '_alembic_tmp_", sa.exc.SAWarning)
                batch_op.create_primary_key(f"pk_{table}", ["tenant_id", column])
    with op.batch_alter_table("job_parse_results", naming_convention=SQLITE_FK_NAMES) as batch_op:
        if not pg:
            batch_op.drop_constraint("fk_job_parse_results_company_id_companies", type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_job_parse_results_company", "companies", ["tenant_id", "company_id"], ["tenant_id", "id"]
        )


def downgrade() -> None:
    """Back to a single tenant. Loses data when more than one tenant exists: rows of the same
    natural key in different tenants then collide."""
    pg = op.get_bind().dialect.name == "postgresql"
    if pg:
        for table in TABLES:
            op.execute(f"DROP POLICY tenant_isolation ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    with op.batch_alter_table("job_parse_results") as batch_op:
        batch_op.drop_constraint("fk_job_parse_results_company", type_="foreignkey")
    for table, column in (("companies", "id"), ("feed_state", "stream")):
        if pg:
            op.drop_constraint(f"{table}_pkey", table, type_="primary")
            op.create_primary_key(f"{table}_pkey", table, [column])
        else:
            with op.batch_alter_table(table, recreate="always") as batch_op:
                batch_op.create_primary_key(f"pk_{table}", [column])
    # Under the names the upgrade drops it by (Postgres's default; SQLITE_FK_NAMES).
    fk_name = "job_parse_results_company_id_fkey" if pg else "fk_job_parse_results_company_id_companies"
    with op.batch_alter_table("job_parse_results") as batch_op:
        batch_op.create_foreign_key(fk_name, "companies", ["company_id"], ["id"], ondelete="SET NULL")

    with op.batch_alter_table("openrouter_usage") as batch_op:
        batch_op.drop_constraint("uq_openrouter_usage_bucket", type_="unique")
        batch_op.create_unique_constraint("uq_openrouter_usage_bucket", USAGE_BUCKET)
    for table, (old, new, column) in NATURAL_KEYS.items():
        op.drop_index(new, table_name=table)
        op.create_index(old, table, [column], unique=True)

    for table in TABLES:
        if table not in TENANT_KEYED:
            op.drop_index(f"ix_{table}_tenant_id", table_name=table)
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("tenant_id")
    op.drop_table("tenants")
