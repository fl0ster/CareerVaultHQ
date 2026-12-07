"""Settings from the environment (prefix ``SCRAPER_``, except the OpenRouter ones, which
share the app's names) or a ``.env`` file. On AWS Lambda the secrets come from SSM first
(``careervault_scraper.aws_env``). The config page can override some of them
(``careervault_scraper.overrides``)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SCRAPER_", env_file=".env", extra="ignore")

    db: str = "sqlite:////data/scraper.db"
    """SQLAlchemy URL of the scraper's own database."""
    token: str = ""
    """Bearer token required on every ``/v1`` call; empty disables auth (bundled mode)."""
    admin_token: str = ""
    """Bearer token for the config page and ``/v1/admin``, for scripts. People sign in with an
    admin account (``python -m careervault_scraper admin reset-password <name>``). Until one
    exists, an empty admin token falls back to ``token`` (open when both are empty)."""
    extra_sources_dir: Path | None = Path("/sources")
    """Folder with drop-in ``<key>.py`` source modules (ignored when missing)."""

    scheduler_enabled: bool = True
    """Run the scrape / retention loop inside the API process."""
    tick_seconds: int = 60
    """How often the scheduler checks for due sources."""
    interval_seconds: int = 12 * 3600
    """Default time between two scrapes of a source."""
    jitter_ratio: float = 0.1
    """Random extra delay, as a share of the interval, so sources do not fire together."""
    retention_days: int = 30
    """Postings older than this are pruned; a feed client that was away longer misses them."""
    allow_run_now: bool = True
    """Whether ``POST /v1/sources/{key}/run`` is offered (a managed service may turn it off)."""

    # --- Serverless (AWS Lambda, docs/managed-aws.md); all off by default ---
    lambda_role: str = ""
    """Which Lambda this process is: ``api`` (feed and config page, behind a Function URL) or
    ``tick`` (the scrape passes, on a schedule, and the operator's actions). Empty off Lambda."""
    tick_function: str = ""
    """Name of the tick Lambda, which "run now" on the api Lambda invokes."""
    tick_budget_seconds: int = 600
    """A tick starts no source after this many seconds; the rest wait for the next one."""
    tick_period_seconds: int | None = None
    """How often the schedule invokes the tick (shown on the config page)."""
    db_null_pool: bool = False
    """A database connection per session, closed with it: an idle Lambda holds none."""

    openrouter_api_key: str = Field("", validation_alias=AliasChoices("SCRAPER_OPENROUTER_API_KEY", "OPENROUTER_API_KEY"))
    """Enables ``POST /v1/postings/{id}/enrich``; empty answers 503."""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_decisions_url: str = "https://openrouter.ai/api/alpha/decisions"
    openrouter_timeout: float = 120.0
    openrouter_chat_model: str = Field(
        "openai/gpt-4o-mini", validation_alias=AliasChoices("SCRAPER_OPENROUTER_CHAT_MODEL", "OPENROUTER_CHAT_MODEL")
    )
    openrouter_decision_model: str = Field(
        "typesafe/jev-1.14",
        validation_alias=AliasChoices("SCRAPER_OPENROUTER_DECISION_MODEL", "OPENROUTER_DECISION_MODEL"),
    )


@lru_cache
def get_settings() -> Settings:
    if os.environ.get("PICA_SSM_PATH"):  # a Lambda of the managed service
        from careervault_scraper import aws_env

        aws_env.load()
    return Settings()
