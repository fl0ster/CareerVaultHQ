"""Settings from the environment (prefix ``SCRAPER_``, except the OpenRouter ones, which
share the app's names) or a ``.env`` file."""

from __future__ import annotations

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
    """Bearer token for the config page and ``/v1/admin`` (changing sources, runs). Empty
    falls back to ``token``. Set it on a managed service, whose clients share ``token``."""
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
    return Settings()
