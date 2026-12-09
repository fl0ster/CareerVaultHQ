"""Settings from the environment (prefix ``SCRAPER_``) or a ``.env`` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SCRAPER_", env_file=".env", extra="ignore")

    db: str = "sqlite:////data/scraper.db"
    """SQLAlchemy URL of the scraper's own database (sources and runs)."""
    admin_token: str = ""
    """Bearer token for the config page and ``/v1/admin``; empty leaves them open (LAN only)."""

    repository_url: str = "http://job-repository:8100"
    """The job repository the scraped pages are pushed to."""
    ingest_token: str = ""
    """The repository's ingest token. Empty: read from ``ingest_token_file``."""
    ingest_token_file: Path | None = None
    """The repository's generated token file, on its volume mounted read-only (bundled mode)."""
    repository_timeout: float = 60.0

    scheduler_enabled: bool = True
    """Run the scrape loop inside the API process."""
    tick_seconds: int = 60
    """How often the scheduler checks for due sources."""
    interval_seconds: int = 12 * 3600
    """Default time between two scrapes of a source."""
    jitter_ratio: float = 0.1
    """Random extra delay, as a share of the interval, so sources do not fire together."""

    def effective_ingest_token(self) -> str:
        if self.ingest_token:
            return self.ingest_token
        if self.ingest_token_file is not None and self.ingest_token_file.is_file():
            return self.ingest_token_file.read_text().strip()
        return ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
