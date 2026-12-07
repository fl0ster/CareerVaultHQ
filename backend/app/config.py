import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CareerVaultHQ"
    # The release this build is (``X.Y.Z``); CI bakes it into the image (``APP_VERSION``).
    # ``dev`` (a local build) or ``sha-*`` (an unreleased one) never sees updates.
    app_version: str = "dev"
    # Self-hosted only: ask GitHub (``update_repo``'s latest release) whether a newer version
    # exists, to show "New version" in the menu. Off: no outbound call. Never in multitenant.
    update_check: bool = True
    update_repo: str = "fl0ster/careervaulthq"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    api_prefix: str = "/api"
    # NoDecode: read the raw env string and let _split_origins parse the comma list.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"
    # SQLAlchemy URL. Defaults to a local SQLite file for development/tests;
    # docker-compose points it at the persistent /data volume (sqlite:////data/careervault.db).
    database_url: str = f"sqlite:///{BACKEND_DIR / 'careervault.db'}"
    # Managed service: anyone can sign up, and each account gets a tenant of its own (see
    # app.tenancy). Off (self-hosted): one account, created on the first visit.
    multitenant: bool = False
    # How long a sign-in lasts (days).
    session_days: int = 30

    # --- Managed service guardrails (docs/managed-aws.md) ---
    # Read only with ``multitenant`` on; a self-hosted install ignores them all.
    # Sign-up closes once this many accounts exist (unset: no cap) ...
    max_tenants: int | None = None
    # ... and, when set, needs this invite code.
    signup_invite_code: str = ""
    # LLM spend allowed per tenant per UTC calendar month on the ``free`` plan, in USD (unset:
    # unlimited). Checked before every OpenRouter call (``app.services.llm_budget``).
    llm_monthly_limit_usd: float | None = None
    # Jobs scored automatically per tenant per UTC day, newest first (unset: no cap) ...
    evaluation_daily_cap: int | None = None
    # ... only among jobs parsed within this many days (unset: 7, as self-hosted).
    evaluation_max_age_days: int | None = None

    # --- Serverless (AWS Lambda, docs/managed-aws.md) ---
    # All empty or off by default: a self-hosted install and docker compose never use them.
    # Which Lambda this process is: "api" (behind CloudFront), "worker" (runs the jobs SQS
    # delivers), "admin" (migrations and operator actions); empty when not on Lambda. The
    # worker and admin get ``POST /_lambda/event`` (app.api.routes.lambda_events).
    lambda_role: str = ""
    # SQS queue the background jobs go to instead of RQ (app.lambda_jobs); set: no Redis.
    job_queue_url: str = ""
    # A job may run this long (seconds), whatever its own timeout: the worker Lambda stops at 900.
    worker_time_budget_seconds: int = 840
    # S3 bucket for CVs, LaTeX and CV imports, instead of the local folders (app.storage) ...
    storage_bucket: str = ""
    # ... reached only through this role, assumed per tenant (it can read its own files only).
    files_role_arn: str = ""
    # Open a database connection per session instead of pooling them, so that an idle Lambda
    # holds none and Aurora can pause.
    database_null_pool: bool = False
    # Bring the database to the latest migration at startup. Off on Lambda: the admin
    # function's "migrate" action runs them, once per deploy.
    run_migrations_on_start: bool = True
    # Requests must carry this value in ``x-origin-verify`` (CloudFront adds it), so the Lambda
    # URL can't be called around CloudFront. Empty: not checked.
    origin_verify: str = ""
    # Header holding the client's IP, set by the proxy in front (CloudFront: ``x-viewer-ip``).
    # Empty: the connection's address. Used by the rate limits.
    client_ip_header: str = ""

    # --- Observability (app.observability) ---
    # Sentry DSN for error reports (empty: off). Needs the ``observability`` extra.
    sentry_dsn: str = ""
    sentry_environment: str = "production"

    # --- Background jobs (Redis Queue) ---
    # docker-compose points this at the bundled redis service (redis://redis:6379/0).
    redis_url: str = "redis://localhost:6379/0"
    queue_name: str = "jobs"
    # How long a finished/failed job stays queryable via GET /latex/jobs/{id} (seconds).
    job_result_ttl: int = 3600

    # --- LaTeX -> PDF ---
    latex_upload_root: Path = BACKEND_DIR / "static" / "uploads"
    latex_jobs_root: Path = BACKEND_DIR / "static" / "jobs"
    latex_compiler: str = "pdflatex"
    # pdflatex is run this many times so cross-references / layout settle.
    latex_passes: int = 2
    # Hard limit per compile job (seconds); the Pi 2 is slow, so be generous.
    latex_timeout: int = 300
    # Reject uploads larger than this (bytes).
    latex_max_upload_bytes: int = 2 * 1024 * 1024

    # --- CV generation (app.tasks.cv) ---
    # Where generated CVs are written (``<cv_root>/<generated_cv_id>/cv.{tex,pdf}``);
    # shared by API and worker.
    cv_root: Path = BACKEND_DIR / "static" / "cv"
    # How many OpenRouter requests one generation keeps in flight at once.
    cv_max_workers: int = 4
    # Hard limit for one generation (RQ ``job_timeout``, seconds): dozens of LLM calls plus
    # pdflatex, which is slow on the Pi.
    cv_timeout: int = 1800
    # Timeline rules (see ``app.tasks.cv.history``): at most this many roles are listed in
    # full (never more); older ones are condensed into "Additional experience" ...
    cv_max_entries: int = 5
    # ... at least this many recent roles are listed in full when the history has enough,
    # backfilling with the most relevant removed roles even if they are a poor fit ...
    cv_min_entries: int = 3
    # ... a role at or above this relevance may win an overlap as the shorter job ...
    cv_high_relevance: float = 0.6
    # ... a role below this relevance is always condensed, even if it leaves a gap ...
    cv_irrelevant_relevance: float = 0.25
    # ... and a losing shorter job is trimmed instead of dropped when it alone covers at
    # least this many months.
    cv_min_months: int = 3

    # --- CV import (app.tasks.cv_import) ---
    # Uploaded CV PDFs wait here for the worker, which deletes them once parsed.
    cv_import_upload_root: Path = BACKEND_DIR / "static" / "cv_import"
    # Reject uploads larger than this (bytes).
    cv_import_max_upload_bytes: int = 10 * 1024 * 1024
    # Only the first pages / characters of the extracted text are sent to the LLM.
    cv_import_max_pages: int = 10
    cv_import_max_chars: int = 60_000
    # Fewer non-whitespace characters than this means the PDF has no text layer (a scan).
    cv_import_min_text_chars: int = 200

    # --- OpenRouter (LLM calls) ---
    # API key from https://openrouter.ai/keys. Calls fail with 503 when it is empty.
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # Jev Decisions API (https://openrouter.ai/docs/guides/community/jev): typed answers
    # (probabilities) to questions about a ``state`` instead of free text.
    openrouter_decisions_url: str = "https://openrouter.ai/api/alpha/decisions"
    # Models are set per call in ``app/llm_calls.py``. This optional TOML file overrides them
    # per deployment (``[models]`` table, key = call key); see ``llm_models.example.toml``.
    openrouter_models_file: Path = BACKEND_DIR / "llm_models.toml"
    # Per-request HTTP timeout (seconds).
    openrouter_timeout: float = 120.0
    # Optional attribution headers shown on openrouter.ai rankings.
    openrouter_site_url: str = ""
    openrouter_site_name: str = "CareerVaultHQ"

    # --- Job evaluation (app.tasks.evaluate / app.scheduler) ---
    # How often the scheduler enqueues a catch-up ``evaluate_pending_jobs`` run (seconds).
    evaluate_interval_seconds: int = 15 * 60
    # Longest the scheduler waits after consecutive failed catch-up runs (seconds).
    evaluate_max_backoff_seconds: int = 6 * 3600
    # Jobs scored per catch-up run, so one run does not hog the single worker.
    evaluate_batch_size: int = 50
    # A (job, profile) pair whose OpenRouter call failed is retried after
    # ``evaluate_retry_backoff_seconds * 2**(attempts-1)``, at most ``evaluate_max_attempts`` times.
    evaluate_max_attempts: int = 3
    evaluate_retry_backoff_seconds: int = 30 * 60
    # A job with an evaluation whose ``match_probability`` is at or above this is relevant:
    # the daily cleanup never removes it (nor its parse result).
    relevant_job_threshold: float = 0.6
    # A job whose location check (probability that it accepts candidates from
    # ``CandidateDetails.country``) is below this is scored 0 without the skill-fit call.
    location_match_threshold: float = 0.5

    # --- Cleanup (app.tasks.cleanup / app.scheduler) ---
    # How often the scheduler enqueues a cleanup run (seconds; daily by default) ...
    cleanup_interval_seconds: int = 24 * 3600
    # ... deleting unprotected jobs / parse results older than this many days.
    cleanup_max_age_days: int = 45

    # --- Job feed (the scraper service, app.integrations.scraper / app.tasks.ingest) ---
    # Base URL of the scraper's API: the bundled container by default, or a managed service.
    scraper_url: str = "http://scraper:8100"
    # Bearer token for the scraper (required by a managed service; empty for the bundled one).
    scraper_token: str = ""
    # Timeout of one scraper request (seconds).
    scraper_timeout: float = 30.0
    # How often the scheduler enqueues a feed sync (``ingest_postings``), in seconds.
    feed_sync_interval_seconds: int = 15 * 60
    # Postings requested per feed page.
    feed_page_size: int = 100
    # Also download each posting's raw page HTML (stored in ``jobs.html``; costs disk space).
    feed_include_html: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator(
        "max_tenants", "llm_monthly_limit_usd", "evaluation_daily_cap", "evaluation_max_age_days", mode="before"
    )
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        # docker compose passes an unset ``${VAR:-}`` as an empty string.
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator(
        "frontend_dist", "latex_upload_root", "latex_jobs_root", "cv_root", "cv_import_upload_root", mode="before"
    )
    @classmethod
    def _resolve_path(cls, value: object) -> object:
        if isinstance(value, str):
            path = Path(value)
            return path if path.is_absolute() else (BACKEND_DIR / path).resolve()
        return value


@lru_cache
def get_settings() -> Settings:
    if os.environ.get("PICA_SSM_PATH"):  # a Lambda of the serverless managed service
        from app import aws_env

        aws_env.load()
    return Settings()
