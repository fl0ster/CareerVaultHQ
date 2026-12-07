"""Settings the config page can change (``settings_overrides``).

An override beats the environment, so the operator of a managed service can tune the
scraper without a redeploy. Only the settings in ``SettingsPatch`` can be changed this way.
Secrets and what the deployment decides (the database, the tokens, the tick schedule) stay
in the environment. ``effective_settings`` is the environment's ``Settings`` with the
overrides applied. The scheduler reads it once per pass, and the API once per request.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from careervault_scraper.config import Settings
from careervault_scraper.store import SettingOverride, Source

MIN_INTERVAL_SECONDS = 15 * 60
MODEL_ID = r"^[A-Za-z0-9][\w.:/@-]*$"

FIELDS = {
    # config page name -> Settings field
    "interval_seconds": "interval_seconds",
    "jitter_ratio": "jitter_ratio",
    "retention_days": "retention_days",
    "allow_run_now": "allow_run_now",
    "chat_model": "openrouter_chat_model",
    "decision_model": "openrouter_decision_model",
}


class SettingsPatch(BaseModel):
    """``PATCH /v1/admin/settings``: the settings to change; ``null`` goes back to the
    environment's value."""

    model_config = ConfigDict(extra="forbid")

    interval_seconds: int | None = Field(default=None, ge=MIN_INTERVAL_SECONDS, le=30 * 24 * 3600)
    jitter_ratio: float | None = Field(default=None, ge=0, le=1)
    retention_days: int | None = Field(default=None, ge=1, le=365)
    allow_run_now: bool | None = None
    chat_model: str | None = Field(default=None, max_length=128, pattern=MODEL_ID)
    decision_model: str | None = Field(default=None, max_length=128, pattern=MODEL_ID)


Origin = Literal["default", "env", "override"]


def stored(session: Session) -> dict[str, Any]:
    return {row.key: row.value for row in session.scalars(select(SettingOverride)) if row.key in FIELDS}


def effective_settings(session: Session, base: Settings) -> Settings:
    values = {FIELDS[key]: value for key, value in stored(session).items()}
    return base.model_copy(update=values) if values else base


def origins(session: Session, base: Settings) -> dict[str, Origin]:
    """Where each editable setting's value comes from."""
    overridden = stored(session)
    return {
        key: "override" if key in overridden else "env" if field in base.model_fields_set else "default"
        for key, field in FIELDS.items()
    }


def apply(session: Session, patch: SettingsPatch) -> None:
    """Store the settings in ``patch`` (``null`` removes the override) and commit."""
    for key in patch.model_fields_set:
        value = getattr(patch, key)
        if value is None:
            remove(session, key, commit=False)
            continue
        row = session.get(SettingOverride, key)
        if row is None:
            session.add(SettingOverride(key=key, value=value))
        else:
            row.value = value
    if "interval_seconds" in patch.model_fields_set:
        _replan(session)
    session.commit()


def remove(session: Session, key: str, *, commit: bool = True) -> None:
    session.execute(delete(SettingOverride).where(SettingOverride.key == key))
    if key == "interval_seconds":
        _replan(session)
    if commit:
        session.commit()


def _replan(session: Session) -> None:
    """Sources on the default interval are planned again on the next pass."""
    session.execute(update(Source).where(Source.interval_seconds.is_(None)).values(next_scrape_at=None))
