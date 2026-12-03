"""Baseline: the schema as it was when Alembic was introduced.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

Idempotent, so it serves fresh databases and adopts the ones created before Alembic (by
``Base.metadata.create_all`` plus the hand-written patching ``app.db.init_db`` used to do):

1. ``create_all(checkfirst=True)`` of the frozen tables below creates whatever is missing.
2. Columns added to tables after they were first created are added to older databases.
3. Columns and tables no longer in the models are dropped from older databases.
4. Indexes missing from tables that already existed are created.

The tables are a frozen copy, not ``app.models``: later model changes go in later revisions.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

metadata = sa.MetaData()

sa.Table(
    "application_statuses",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("key", sa.String(length=64), nullable=False),
    sa.Column("label", sa.String(length=128), nullable=False),
    sa.Column("position", sa.Integer(), nullable=False),
    sa.Column("next_key", sa.String(length=64), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_application_statuses_key", "key", unique=True),
)

sa.Table(
    "candidate_details",
    metadata,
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
    sa.Column("photo", sa.Text(), nullable=False),
    sa.Column("languages", sa.JSON(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
)

sa.Table(
    "candidate_profiles",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("content", sa.Text(), nullable=False),
    sa.Column("work_history_id", sa.String(length=256), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
)

sa.Table(
    "companies",
    metadata,
    sa.Column("id", sa.String(length=256), nullable=False),
    sa.Column("name", sa.String(length=256), nullable=False),
    sa.Column("notes", sa.Text(), nullable=False),
    sa.Column("tag", sa.String(length=32), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
)

sa.Table(
    "cv_settings",
    metadata,
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("consent_text", sa.Text(), nullable=False),
    sa.Column("max_entries", sa.Integer(), nullable=True),
    sa.Column("min_entries", sa.Integer(), nullable=True),
    sa.Column("high_relevance", sa.Float(), nullable=True),
    sa.Column("irrelevant_relevance", sa.Float(), nullable=True),
    sa.Column("min_months", sa.Integer(), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
)

sa.Table(
    "feed_state",
    metadata,
    sa.Column("stream", sa.String(length=128), nullable=False),
    sa.Column("cursor", sa.Integer(), nullable=False),
    sa.Column("value", sa.Text(), nullable=True),
    sa.Column("last_error", sa.Text(), nullable=True),
    sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("truncated_at", sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint("stream"),
)

sa.Table(
    "gmail_monitor_settings",
    metadata,
    sa.Column("id", sa.Integer(), nullable=False),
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

sa.Table(
    "openrouter_usage",
    metadata,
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
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("hour", "source", "kind", "model", "status", name="uq_openrouter_usage_bucket"),
    sa.Index("ix_openrouter_usage_hour", "hour"),
)

sa.Table(
    "scrape_sources",
    metadata,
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
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_scrape_sources_key", "key", unique=True),
)

sa.Table(
    "support_prompt",
    metadata,
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("first_shown_at", sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint("id"),
)

sa.Table(
    "scrape_runs",
    metadata,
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
    sa.ForeignKeyConstraint(["source_id"], ["scrape_sources.id"], ondelete="SET NULL"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_scrape_runs_rq_job_id", "rq_job_id"),
    sa.Index("ix_scrape_runs_source_id", "source_id"),
)

sa.Table(
    "jobs",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("link", sa.String(length=2048), nullable=False),
    sa.Column("source_id", sa.Integer(), nullable=False),
    sa.Column("html", sa.Text(), nullable=True),
    sa.Column("scrape_run_id", sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(["scrape_run_id"], ["scrape_runs.id"], ondelete="SET NULL"),
    sa.ForeignKeyConstraint(["source_id"], ["scrape_sources.id"], ondelete="RESTRICT"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_jobs_link", "link", unique=True),
    sa.Index("ix_jobs_scrape_run_id", "scrape_run_id"),
    sa.Index("ix_jobs_source_id", "source_id"),
)

sa.Table(
    "job_parse_results",
    metadata,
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
    sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="SET NULL"),
    sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_job_parse_results_company_id", "company_id"),
    sa.Index("ix_job_parse_results_feed_posting_id", "feed_posting_id"),
    sa.Index("ix_job_parse_results_job_id", "job_id", unique=True),
)

sa.Table(
    "pending_job_parse_runs",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("job_id", sa.Integer(), nullable=False),
    sa.Column("rq_job_id", sa.String(length=64), nullable=True),
    sa.Column("status", sa.String(length=16), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("error", sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_pending_job_parse_runs_job_id", "job_id"),
    sa.Index("ix_pending_job_parse_runs_rq_job_id", "rq_job_id"),
    sa.Index("ix_pending_job_parse_runs_status", "status"),
)

sa.Table(
    "generated_cvs",
    metadata,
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
    sa.ForeignKeyConstraint(
        ["base_cv_id"],
        ["generated_cvs.id"],
    ),
    sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_generated_cvs_job_parse_result_id", "job_parse_result_id"),
    sa.Index("ix_generated_cvs_rq_job_id", "rq_job_id"),
    sa.Index("ix_generated_cvs_status", "status"),
)

sa.Table(
    "job_decisions",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
    sa.Column("decision", sa.String(length=16), nullable=False),
    sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_job_decisions_job_parse_result_id", "job_parse_result_id", unique=True),
)

sa.Table(
    "job_evaluation_failures",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
    sa.Column("candidate_profile_id", sa.Integer(), nullable=False),
    sa.Column("attempts", sa.Integer(), nullable=False),
    sa.Column("last_error", sa.Text(), nullable=True),
    sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["candidate_profile_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
    sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("job_parse_result_id", "candidate_profile_id", name="uq_job_evaluation_failure_pair"),
    sa.Index("ix_job_evaluation_failures_candidate_profile_id", "candidate_profile_id"),
    sa.Index("ix_job_evaluation_failures_job_parse_result_id", "job_parse_result_id"),
    sa.Index("ix_job_evaluation_failures_next_attempt_at", "next_attempt_at"),
)

sa.Table(
    "job_evaluations",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("job_parse_result_id", sa.Integer(), nullable=False),
    sa.Column("candidate_profile_id", sa.Integer(), nullable=False),
    sa.Column("match_probability", sa.Float(), nullable=False),
    sa.Column("location_probability", sa.Float(), nullable=True),
    sa.Column("model", sa.String(length=128), nullable=True),
    sa.Column("explanation", sa.Text(), nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["candidate_profile_id"], ["candidate_profiles.id"], ondelete="CASCADE"),
    sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("job_parse_result_id", "candidate_profile_id", name="uq_job_evaluation_pair"),
    sa.Index("ix_job_evaluations_candidate_profile_id", "candidate_profile_id"),
    sa.Index("ix_job_evaluations_job_parse_result_id", "job_parse_result_id"),
)

sa.Table(
    "applications",
    metadata,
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
    sa.ForeignKeyConstraint(["generated_cv_id"], ["generated_cvs.id"], ondelete="SET NULL"),
    sa.ForeignKeyConstraint(["job_evaluation_id"], ["job_evaluations.id"], ondelete="SET NULL"),
    sa.ForeignKeyConstraint(["job_parse_result_id"], ["job_parse_results.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_applications_generated_cv_id", "generated_cv_id"),
    sa.Index("ix_applications_job_evaluation_id", "job_evaluation_id"),
    sa.Index("ix_applications_job_parse_result_id", "job_parse_result_id", unique=True),
)

sa.Table(
    "application_events",
    metadata,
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
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
    sa.ForeignKeyConstraint(["status_id"], ["application_statuses.id"], ondelete="RESTRICT"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_application_events_application_id", "application_id"),
    sa.Index("ix_application_events_planned", "planned"),
    sa.Index("ix_application_events_status_id", "status_id"),
)

sa.Table(
    "gmail_interview_mails",
    metadata,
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
    sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_gmail_interview_mails_application_id", "application_id"),
    sa.Index("ix_gmail_interview_mails_message_id", "message_id", unique=True),
    sa.Index("ix_gmail_interview_mails_outcome", "outcome"),
)

sa.Table(
    "gmail_processed_mails",
    metadata,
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
    sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_gmail_processed_mails_application_id", "application_id"),
    sa.Index("ix_gmail_processed_mails_message_id", "message_id", unique=True),
    sa.Index("ix_gmail_processed_mails_outcome", "outcome"),
)

sa.Table(
    "work_history",
    metadata,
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
    sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="SET NULL"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_work_history_application_id", "application_id", unique=True),
    sa.Index("ix_work_history_date_start", "date_start"),
)

sa.Table(
    "work_journal_entries",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("work_history_id", sa.Integer(), nullable=False),
    sa.Column("logged_on", sa.Date(), nullable=False),
    sa.Column("body", sa.Text(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["work_history_id"], ["work_history.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.Index("ix_work_journal_entries_logged_on", "logged_on"),
    sa.Index("ix_work_journal_entries_work_history_id", "work_history_id"),
)

sa.Table(
    "work_journal_months",
    metadata,
    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
    sa.Column("work_history_id", sa.Integer(), nullable=False),
    sa.Column("month", sa.Date(), nullable=False),
    sa.Column("summary", sa.Text(), nullable=False),
    sa.Column("accomplishments", sa.JSON(), nullable=False),
    sa.Column("tech", sa.JSON(), nullable=False),
    sa.Column("source_hash", sa.String(length=64), nullable=False),
    sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["work_history_id"], ["work_history.id"], ondelete="CASCADE"),
    sa.PrimaryKeyConstraint("id"),
    sa.UniqueConstraint("work_history_id", "month"),
    sa.Index("ix_work_journal_months_work_history_id", "work_history_id"),
)


ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "applications": {
        "start_date": "DATE",
        "salary_override": "JSON",
        "work_mode_override": "VARCHAR(16)",
        "cv_overrides": "JSON",
        "career_growth": "JSON",
    },
    "generated_cvs": {
        "overrides": "JSON",
        "base_cv_id": "INTEGER REFERENCES generated_cvs(id)",
    },
    "work_history": {
        "application_id": "INTEGER REFERENCES applications(id) ON DELETE SET NULL",
        "prefill_state": "VARCHAR(16)",
        "kind": "VARCHAR(16) NOT NULL DEFAULT 'job'",
        "transition": "VARCHAR(16)",
        "journal_context": "TEXT",
        "journal_tech": "JSON",
        "journal_hash": "VARCHAR(64)",
        "journal_failed_hash": "VARCHAR(64)",
        "journal_warnings": "JSON",
        "journal_failed_months": "JSON",
        "exclude_from_cv": "BOOLEAN NOT NULL DEFAULT 0",
    },
    "application_events": {
        "source": "VARCHAR(16) NOT NULL DEFAULT 'manual'",
        "source_ref": "VARCHAR(128)",
        "stage_entry": "BOOLEAN NOT NULL DEFAULT 0",
    },
    "job_parse_results": {
        "interview_steps": "JSON",
        "technologies": "JSON",
        "salary": "JSON",
        "work_mode": "VARCHAR(16)",
    },
    "candidate_details": {
        "photo": "TEXT NOT NULL DEFAULT ''",
        "country": "VARCHAR(128) NOT NULL DEFAULT ''",
    },
    "job_evaluations": {
        "explanation": "TEXT",
        "model": "VARCHAR(128)",
        "location_probability": "FLOAT",
    },
    "gmail_monitor_settings": {
        "interview_label": "VARCHAR(128) NOT NULL DEFAULT 'interview-steps-registered'",
    },
}
"""Columns added to tables before Alembic, after the tables were first created: added with
``ALTER TABLE`` (which is why they are raw DDL with SQLite-friendly defaults)."""

DROPPED_COLUMNS: dict[str, list[str]] = {
    "candidate_details": ["education", "certifications", "consent_text"],
    "gmail_monitor_settings": ["email"],
    "job_evaluations": ["openrouter_call_id"],
}
"""Columns removed from the models before Alembic. Education and certifications moved to
``work_history`` (``kind``); the Gmail monitor uses the e-mail of the personal details; the
consent clause is in ``cv_settings``; job evaluations keep their ``model`` instead of a link
to the dropped ``openrouter_calls``."""

DROPPED_TABLES: list[str] = ["openrouter_calls"]
"""Tables removed from the models before Alembic: ``openrouter_calls`` (one row per call,
with its prompt and response) was replaced by the hourly totals in ``openrouter_usage``."""


def upgrade() -> None:
    bind = op.get_bind()
    metadata.create_all(bind, checkfirst=True)

    inspector = sa.inspect(bind)
    for table, columns in ADDED_COLUMNS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name not in existing:
                op.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

    inspector = sa.inspect(bind)
    for table, columns in DROPPED_COLUMNS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        obsolete = [name for name in columns if name in existing]
        if not obsolete:
            continue
        # Indexes on a dropped column would make SQLite refuse the drop (and batch mode
        # would try to recreate them on the new table).
        for index in inspector.get_indexes(table):
            if index["name"] and set(obsolete) & set(index["column_names"]):
                op.execute(f"DROP INDEX IF EXISTS {index['name']}")
        # Batch mode rebuilds the table, which also handles a column named in a table-level
        # FOREIGN KEY clause (SQLite refuses ALTER TABLE ... DROP COLUMN on those).
        with op.batch_alter_table(table, recreate="always") as batch_op:
            for name in obsolete:
                batch_op.drop_column(name)

    for table in DROPPED_TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")

    # ``create_all`` skipped the tables that existed, so also their indexes added since.
    for table in metadata.sorted_tables:
        for index in table.indexes:
            index.create(bind, checkfirst=True)


def downgrade() -> None:
    metadata.drop_all(op.get_bind())
