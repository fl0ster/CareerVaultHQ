"""Baseline: the whole schema, squashing the former revisions ``0001`` to ``0015``.

It keeps the id ``0015`` so a database already migrated to the old ``0015`` counts as up to
date and runs nothing. Older databases are no longer supported: recreate them.

On Postgres every tenant table gets the ``tenant_isolation`` row-level security policy,
forced on the table owner too: rows are visible and writable only while ``app.tenant_id``
(set per transaction by ``app.tenancy``) names their tenant. A later data migration has to
``set_config('app.tenant_id', ...)`` for each tenant it touches.

Revision ID: 0015
Revises:
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RLS_TABLES = (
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
    "job_category_settings",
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
POLICY = "tenant_id = current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.create_table(
        "application_statuses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("next_key", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("application_statuses", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_application_statuses_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index("uq_application_statuses_tenant_key", ["tenant_id", "key"], unique=True)

    op.create_table(
        "candidate_details",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("first_name", sa.String(length=128), nullable=False),
        sa.Column("last_name", sa.String(length=128), nullable=False),
        sa.Column("email", sa.String(length=256), nullable=False),
        sa.Column("phone", sa.String(length=64), nullable=False),
        sa.Column("website", sa.String(length=512), nullable=False),
        sa.Column("github", sa.String(length=512), nullable=False),
        sa.Column("linkedin", sa.String(length=512), nullable=False),
        sa.Column("location", sa.String(length=256), nullable=False),
        sa.Column("country", sa.String(length=128), nullable=False),
        sa.Column("growth_reach", sa.Integer(), server_default="2", nullable=False),
        sa.Column("work_modes", sa.JSON(), server_default='["remote", "hybrid", "office"]', nullable=False),
        sa.Column("photo", sa.Text(), nullable=False),
        sa.Column("languages", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("candidate_details", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_candidate_details_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("work_history_id", sa.String(length=256), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("candidate_profiles", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_candidate_profiles_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "companies",
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("id", sa.String(length=256), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("tag", sa.String(length=32), nullable=True),
        sa.Column("filtered_out", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_table(
        "cv_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("consent_text", sa.Text(), nullable=False),
        sa.Column("max_entries", sa.Integer(), nullable=True),
        sa.Column("min_entries", sa.Integer(), nullable=True),
        sa.Column("high_relevance", sa.Float(), nullable=True),
        sa.Column("irrelevant_relevance", sa.Float(), nullable=True),
        sa.Column("min_months", sa.Integer(), nullable=True),
        sa.Column("trim_overlaps", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("theme", sa.String(length=32), nullable=True),
        sa.Column("photo", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("cv_settings", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_cv_settings_tenant_id"), ["tenant_id"], unique=True)

    op.create_table(
        "feed_state",
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("stream", sa.String(length=128), nullable=False),
        sa.Column("cursor", sa.Integer(), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("truncated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("tenant_id", "stream"),
    )
    op.create_table(
        "gmail_monitor_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("script_url", sa.String(length=1024), nullable=False),
        sa.Column("secret", sa.String(length=128), nullable=False),
        sa.Column("label", sa.String(length=128), nullable=False),
        sa.Column("interview_label", sa.String(length=128), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("lookback_days", sa.Integer(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(length=16), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_summary", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("gmail_monitor_settings", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_gmail_monitor_settings_tenant_id"), ["tenant_id"], unique=True)

    op.create_table(
        "job_category_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("selected", sa.JSON(), nullable=True),
        sa.Column("scores", sa.JSON(), nullable=True),
        sa.Column("scores_key", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("job_category_settings", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_job_category_settings_tenant_id"), ["tenant_id"], unique=True)

    op.create_table(
        "openrouter_usage",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("hour", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=128), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.Column("cost", sa.Float(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "hour", "source", "kind", "model", "status", name="uq_openrouter_usage_bucket"),
    )
    with op.batch_alter_table("openrouter_usage", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_openrouter_usage_hour"), ["hour"], unique=False)
        batch_op.create_index(batch_op.f("ix_openrouter_usage_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "scrape_sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("module_error", sa.Text(), nullable=True),
        sa.Column("health", sa.String(length=16), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_scraped_count", sa.Integer(), nullable=True),
        sa.Column("last_new_count", sa.Integer(), nullable=True),
        sa.Column("interval_seconds", sa.Integer(), nullable=True),
        sa.Column("next_scrape_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("scrape_sources", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_scrape_sources_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index("uq_scrape_sources_tenant_key", ["tenant_id", "key"], unique=True)

    op.create_table(
        "support_prompt",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("first_shown_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("support_prompt", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_support_prompt_tenant_id"), ["tenant_id"], unique=True)

    op.create_table(
        "tenants",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rq_job_id", sa.String(length=64), nullable=True),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scraped_count", sa.Integer(), nullable=False),
        sa.Column("new_count", sa.Integer(), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), nullable=False),
        sa.Column("failed_sources", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["scrape_sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("scrape_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_scrape_runs_rq_job_id"), ["rq_job_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_scrape_runs_source_id"), ["source_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_scrape_runs_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("onboarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("llm_allowance_enabled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("llm_allowance_usd", sa.Float(), nullable=True),
        sa.Column("is_admin", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("llm_tokens_granted", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id"),
    )
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_users_username"), ["username"], unique=True)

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
        "jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("link", sa.String(length=2048), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("html", sa.Text(), nullable=True),
        sa.Column("scrape_run_id", sa.Integer(), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["scrape_run_id"], ["scrape_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_id"], ["scrape_sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_jobs_scrape_run_id"), ["scrape_run_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_jobs_source_id"), ["source_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_jobs_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index("uq_jobs_tenant_link", ["tenant_id", "link"], unique=True)

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_user_sessions_expires_at"), ["expires_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_user_sessions_token_hash"), ["token_hash"], unique=True)
        batch_op.create_index(batch_op.f("ix_user_sessions_user_id"), ["user_id"], unique=False)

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

    op.create_table(
        "job_parse_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("feed_posting_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("company_id", sa.String(length=256), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("interview_steps", sa.JSON(), nullable=True),
        sa.Column("technologies", sa.JSON(), nullable=True),
        sa.Column("salary", sa.JSON(), nullable=True),
        sa.Column("work_mode", sa.String(length=16), nullable=True),
        sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "company_id"], ["companies.tenant_id", "companies.id"], name="fk_job_parse_results_company"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("job_parse_results", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_job_parse_results_company_id"), ["company_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_job_parse_results_feed_posting_id"), ["feed_posting_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_job_parse_results_job_id"), ["job_id"], unique=True)
        batch_op.create_index(batch_op.f("ix_job_parse_results_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "pending_job_parse_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("rq_job_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("pending_job_parse_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_pending_job_parse_runs_job_id"), ["job_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_pending_job_parse_runs_rq_job_id"), ["rq_job_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_pending_job_parse_runs_status"), ["status"], unique=False)
        batch_op.create_index(batch_op.f("ix_pending_job_parse_runs_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "generated_cvs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
        sa.Column("rq_job_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("headline_role", sa.String(length=256), nullable=True),
        sa.Column("core_technologies", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("tex_path", sa.String(length=1024), nullable=True),
        sa.Column("pdf_path", sa.String(length=1024), nullable=True),
        sa.Column("pipeline", sa.JSON(), nullable=True),
        sa.Column("overrides", sa.JSON(), nullable=True),
        sa.Column("base_cv_id", sa.Integer(), nullable=True),
        sa.Column("theme", sa.String(length=32), nullable=True),
        sa.Column("photo", sa.Boolean(), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["base_cv_id"],
            ["generated_cvs.id"],
        ),
        sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("generated_cvs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_generated_cvs_job_parse_result_id"), ["job_parse_result_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_generated_cvs_rq_job_id"), ["rq_job_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_generated_cvs_status"), ["status"], unique=False)
        batch_op.create_index(batch_op.f("ix_generated_cvs_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "job_decisions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("job_decisions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_job_decisions_job_parse_result_id"), ["job_parse_result_id"], unique=True)
        batch_op.create_index(batch_op.f("ix_job_decisions_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "job_evaluation_failures",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
        sa.Column("candidate_profile_id", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["candidate_profile_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_parse_result_id", "candidate_profile_id", name="uq_job_evaluation_failure_pair"),
    )
    with op.batch_alter_table("job_evaluation_failures", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_job_evaluation_failures_candidate_profile_id"), ["candidate_profile_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_job_evaluation_failures_job_parse_result_id"), ["job_parse_result_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_job_evaluation_failures_next_attempt_at"), ["next_attempt_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_job_evaluation_failures_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "job_evaluations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
        sa.Column("candidate_profile_id", sa.Integer(), nullable=False),
        sa.Column("match_probability", sa.Float(), nullable=False),
        sa.Column("location_probability", sa.Float(), nullable=True),
        sa.Column("growth_reach", sa.Integer(), nullable=True),
        sa.Column("work_mode_excluded", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("settings_key", sa.String(length=160), nullable=True),
        sa.Column("score_cache", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["candidate_profile_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_parse_result_id", "candidate_profile_id", name="uq_job_evaluation_pair"),
    )
    with op.batch_alter_table("job_evaluations", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_job_evaluations_candidate_profile_id"), ["candidate_profile_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_job_evaluations_job_parse_result_id"), ["job_parse_result_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_job_evaluations_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
        sa.Column("job_evaluation_id", sa.Integer(), nullable=True),
        sa.Column("generated_cv_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("salary_override", sa.JSON(), nullable=True),
        sa.Column("work_mode_override", sa.String(length=16), nullable=True),
        sa.Column("cv_overrides", sa.JSON(), nullable=True),
        sa.Column("career_growth", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["generated_cv_id"], ["generated_cvs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_evaluation_id"], ["job_evaluations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_applications_generated_cv_id"), ["generated_cv_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_applications_job_evaluation_id"), ["job_evaluation_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_applications_job_parse_result_id"), ["job_parse_result_id"], unique=True)
        batch_op.create_index(batch_op.f("ix_applications_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "application_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("status_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("planned", sa.Boolean(), nullable=False),
        sa.Column("stage_entry", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=16), server_default="manual", nullable=False),
        sa.Column("source_ref", sa.String(length=128), nullable=True),
        sa.Column("prep_sheet", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["status_id"], ["application_statuses.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("application_events", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_application_events_application_id"), ["application_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_application_events_planned"), ["planned"], unique=False)
        batch_op.create_index(batch_op.f("ix_application_events_status_id"), ["status_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_application_events_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "gmail_interview_mails",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.String(length=128), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=True),
        sa.Column("subject", sa.String(length=1024), nullable=False),
        sa.Column("sender", sa.String(length=512), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("present_probability", sa.Float(), nullable=True),
        sa.Column("faithful_probability", sa.Float(), nullable=True),
        sa.Column("steps", sa.JSON(), nullable=True),
        sa.Column("company", sa.String(length=512), nullable=True),
        sa.Column("role", sa.String(length=512), nullable=True),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("gmail_interview_mails", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_gmail_interview_mails_application_id"), ["application_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_gmail_interview_mails_outcome"), ["outcome"], unique=False)
        batch_op.create_index(batch_op.f("ix_gmail_interview_mails_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index("uq_gmail_interview_mails_tenant_message", ["tenant_id", "message_id"], unique=True)

    op.create_table(
        "gmail_processed_mails",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.String(length=128), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=True),
        sa.Column("subject", sa.String(length=1024), nullable=False),
        sa.Column("sender", sa.String(length=512), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("probability", sa.Float(), nullable=True),
        sa.Column("company", sa.String(length=512), nullable=True),
        sa.Column("role", sa.String(length=512), nullable=True),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("gmail_processed_mails", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_gmail_processed_mails_application_id"), ["application_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_gmail_processed_mails_outcome"), ["outcome"], unique=False)
        batch_op.create_index(batch_op.f("ix_gmail_processed_mails_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index("uq_gmail_processed_mails_tenant_message", ["tenant_id", "message_id"], unique=True)

    op.create_table(
        "work_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("kind", sa.String(length=16), server_default="job", nullable=False),
        sa.Column("date_start", sa.Date(), nullable=False),
        sa.Column("date_end", sa.Date(), nullable=True),
        sa.Column("employer", sa.String(length=256), nullable=False),
        sa.Column("role", sa.String(length=256), nullable=False),
        sa.Column("location", sa.String(length=256), nullable=True),
        sa.Column("tech", sa.JSON(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("transition", sa.String(length=16), nullable=True),
        sa.Column("exclude_from_cv", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=True),
        sa.Column("prefill_state", sa.String(length=16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("journal_context", sa.Text(), nullable=True),
        sa.Column("journal_tech", sa.JSON(), nullable=True),
        sa.Column("journal_hash", sa.String(length=64), nullable=True),
        sa.Column("journal_warnings", sa.JSON(), nullable=True),
        sa.Column("journal_failed_hash", sa.String(length=64), nullable=True),
        sa.Column("journal_failed_months", sa.JSON(), nullable=True),
        sa.Column("journal_suggestions", sa.JSON(), nullable=True),
        sa.Column("journal_suggestions_hash", sa.String(length=64), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("work_history", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_work_history_application_id"), ["application_id"], unique=True)
        batch_op.create_index(batch_op.f("ix_work_history_date_start"), ["date_start"], unique=False)
        batch_op.create_index(batch_op.f("ix_work_history_tenant_id"), ["tenant_id"], unique=False)

    op.create_table(
        "work_journal_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("work_history_id", sa.Integer(), nullable=False),
        sa.Column("logged_on", sa.Date(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["work_history_id"], ["work_history.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("work_journal_entries", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_work_journal_entries_logged_on"), ["logged_on"], unique=False)
        batch_op.create_index(batch_op.f("ix_work_journal_entries_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_work_journal_entries_work_history_id"), ["work_history_id"], unique=False)

    op.create_table(
        "work_journal_months",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("work_history_id", sa.Integer(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("accomplishments", sa.JSON(), nullable=False),
        sa.Column("tech", sa.JSON(), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["work_history_id"], ["work_history.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("work_history_id", "month"),
    )
    with op.batch_alter_table("work_journal_months", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_work_journal_months_tenant_id"), ["tenant_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_work_journal_months_work_history_id"), ["work_history_id"], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        for table in RLS_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({POLICY}) WITH CHECK ({POLICY})")


def downgrade() -> None:
    with op.batch_alter_table("work_journal_months", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_work_journal_months_work_history_id"))
        batch_op.drop_index(batch_op.f("ix_work_journal_months_tenant_id"))

    op.drop_table("work_journal_months")
    with op.batch_alter_table("work_journal_entries", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_work_journal_entries_work_history_id"))
        batch_op.drop_index(batch_op.f("ix_work_journal_entries_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_work_journal_entries_logged_on"))

    op.drop_table("work_journal_entries")
    with op.batch_alter_table("work_history", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_work_history_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_work_history_date_start"))
        batch_op.drop_index(batch_op.f("ix_work_history_application_id"))

    op.drop_table("work_history")
    with op.batch_alter_table("gmail_processed_mails", schema=None) as batch_op:
        batch_op.drop_index("uq_gmail_processed_mails_tenant_message")
        batch_op.drop_index(batch_op.f("ix_gmail_processed_mails_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_gmail_processed_mails_outcome"))
        batch_op.drop_index(batch_op.f("ix_gmail_processed_mails_application_id"))

    op.drop_table("gmail_processed_mails")
    with op.batch_alter_table("gmail_interview_mails", schema=None) as batch_op:
        batch_op.drop_index("uq_gmail_interview_mails_tenant_message")
        batch_op.drop_index(batch_op.f("ix_gmail_interview_mails_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_gmail_interview_mails_outcome"))
        batch_op.drop_index(batch_op.f("ix_gmail_interview_mails_application_id"))

    op.drop_table("gmail_interview_mails")
    with op.batch_alter_table("application_events", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_application_events_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_application_events_status_id"))
        batch_op.drop_index(batch_op.f("ix_application_events_planned"))
        batch_op.drop_index(batch_op.f("ix_application_events_application_id"))

    op.drop_table("application_events")
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_applications_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_applications_job_parse_result_id"))
        batch_op.drop_index(batch_op.f("ix_applications_job_evaluation_id"))
        batch_op.drop_index(batch_op.f("ix_applications_generated_cv_id"))

    op.drop_table("applications")
    with op.batch_alter_table("job_evaluations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_job_evaluations_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_job_evaluations_job_parse_result_id"))
        batch_op.drop_index(batch_op.f("ix_job_evaluations_candidate_profile_id"))

    op.drop_table("job_evaluations")
    with op.batch_alter_table("job_evaluation_failures", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_job_evaluation_failures_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_job_evaluation_failures_next_attempt_at"))
        batch_op.drop_index(batch_op.f("ix_job_evaluation_failures_job_parse_result_id"))
        batch_op.drop_index(batch_op.f("ix_job_evaluation_failures_candidate_profile_id"))

    op.drop_table("job_evaluation_failures")
    with op.batch_alter_table("job_decisions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_job_decisions_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_job_decisions_job_parse_result_id"))

    op.drop_table("job_decisions")
    with op.batch_alter_table("generated_cvs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_generated_cvs_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_generated_cvs_status"))
        batch_op.drop_index(batch_op.f("ix_generated_cvs_rq_job_id"))
        batch_op.drop_index(batch_op.f("ix_generated_cvs_job_parse_result_id"))

    op.drop_table("generated_cvs")
    with op.batch_alter_table("pending_job_parse_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_pending_job_parse_runs_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_pending_job_parse_runs_status"))
        batch_op.drop_index(batch_op.f("ix_pending_job_parse_runs_rq_job_id"))
        batch_op.drop_index(batch_op.f("ix_pending_job_parse_runs_job_id"))

    op.drop_table("pending_job_parse_runs")
    with op.batch_alter_table("job_parse_results", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_job_parse_results_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_job_parse_results_job_id"))
        batch_op.drop_index(batch_op.f("ix_job_parse_results_feed_posting_id"))
        batch_op.drop_index(batch_op.f("ix_job_parse_results_company_id"))

    op.drop_table("job_parse_results")
    with op.batch_alter_table("early_access_requests", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_early_access_requests_invite_code_id"))
        batch_op.drop_index(batch_op.f("ix_early_access_requests_email"))

    op.drop_table("early_access_requests")
    with op.batch_alter_table("user_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_sessions_user_id"))
        batch_op.drop_index(batch_op.f("ix_user_sessions_token_hash"))
        batch_op.drop_index(batch_op.f("ix_user_sessions_expires_at"))

    op.drop_table("user_sessions")
    with op.batch_alter_table("jobs", schema=None) as batch_op:
        batch_op.drop_index("uq_jobs_tenant_link")
        batch_op.drop_index(batch_op.f("ix_jobs_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_jobs_source_id"))
        batch_op.drop_index(batch_op.f("ix_jobs_scrape_run_id"))

    op.drop_table("jobs")
    with op.batch_alter_table("invite_codes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_invite_codes_used_by_user_id"))
        batch_op.drop_index(batch_op.f("ix_invite_codes_code"))

    op.drop_table("invite_codes")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_users_username"))

    op.drop_table("users")
    with op.batch_alter_table("scrape_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_scrape_runs_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_scrape_runs_source_id"))
        batch_op.drop_index(batch_op.f("ix_scrape_runs_rq_job_id"))

    op.drop_table("scrape_runs")
    op.drop_table("tenants")
    with op.batch_alter_table("support_prompt", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_support_prompt_tenant_id"))

    op.drop_table("support_prompt")
    with op.batch_alter_table("scrape_sources", schema=None) as batch_op:
        batch_op.drop_index("uq_scrape_sources_tenant_key")
        batch_op.drop_index(batch_op.f("ix_scrape_sources_tenant_id"))

    op.drop_table("scrape_sources")
    with op.batch_alter_table("openrouter_usage", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_openrouter_usage_tenant_id"))
        batch_op.drop_index(batch_op.f("ix_openrouter_usage_hour"))

    op.drop_table("openrouter_usage")
    with op.batch_alter_table("job_category_settings", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_job_category_settings_tenant_id"))

    op.drop_table("job_category_settings")
    with op.batch_alter_table("gmail_monitor_settings", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_gmail_monitor_settings_tenant_id"))

    op.drop_table("gmail_monitor_settings")
    op.drop_table("feed_state")
    with op.batch_alter_table("cv_settings", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_cv_settings_tenant_id"))

    op.drop_table("cv_settings")
    op.drop_table("companies")
    with op.batch_alter_table("candidate_profiles", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_candidate_profiles_tenant_id"))

    op.drop_table("candidate_profiles")
    with op.batch_alter_table("candidate_details", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_candidate_details_tenant_id"))

    op.drop_table("candidate_details")
    with op.batch_alter_table("application_statuses", schema=None) as batch_op:
        batch_op.drop_index("uq_application_statuses_tenant_key")
        batch_op.drop_index(batch_op.f("ix_application_statuses_tenant_id"))

    op.drop_table("application_statuses")
