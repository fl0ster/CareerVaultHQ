"""Settings from the environment (prefix ``JOB_REPOSITORY_``, except the OpenRouter ones,
which share the app's names) or a ``.env`` file."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JOB_REPOSITORY_", env_file=".env", extra="ignore")

    db: str = "sqlite:////data/job-repository.db"
    """SQLAlchemy URL of the repository's database."""
    token: str = ""
    """Bearer token required on every read ``/v1`` call; empty disables it (bundled mode)."""
    ingest_token: str = ""
    """Bearer token of the scraper that may push (``/v1/ingest``). Empty: one is generated
    into ``ingest_token_file`` (see ``effective_ingest_token``). Ingest is never open."""
    ingest_token_file: Path = Path("/data/ingest-token")
    retention_days: int = 30
    """Postings no listing showed for this long are pruned; a feed client away longer misses them."""

    openrouter_api_key: str = Field(
        "", validation_alias=AliasChoices("JOB_REPOSITORY_OPENROUTER_API_KEY", "OPENROUTER_API_KEY")
    )
    """Enables ``POST /v1/postings/{id}/enrich``; empty answers 503."""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_decisions_url: str = "https://openrouter.ai/api/alpha/decisions"
    openrouter_timeout: float = 120.0
    openrouter_chat_model: str = Field(
        "openai/gpt-4o-mini",
        validation_alias=AliasChoices("JOB_REPOSITORY_OPENROUTER_CHAT_MODEL", "OPENROUTER_CHAT_MODEL"),
    )
    openrouter_decision_model: str = Field(
        "typesafe/jev-1.14",
        validation_alias=AliasChoices("JOB_REPOSITORY_OPENROUTER_DECISION_MODEL", "OPENROUTER_DECISION_MODEL"),
    )

    def effective_ingest_token(self) -> str:
        """``ingest_token``, else the one in ``ingest_token_file``, created (owner-only) on
        first use. A bundled scraper reads that file from the shared volume."""
        if self.ingest_token:
            return self.ingest_token
        path = self.ingest_token_file
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as file:
                file.write(secrets.token_urlsafe(32))
        token = path.read_text().strip()
        if not token:
            raise RuntimeError(f"{path} is empty")
        return token


@lru_cache
def get_settings() -> Settings:
    return Settings()
