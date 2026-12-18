"""CV settings: the consent clause printed at the end of every CV, the theme CVs are typeset
in (``app.tasks.cv.themes``), whether they print the profile picture (``photo``, off by
default) and the timeline rules (see ``app.tasks.cv.history``).

* ``GET /api/cv-settings`` returns the consent clause, the theme and every theme on offer, the
  rules in effect, the defaults and which rules are overridden.
* ``trim_overlaps`` (on by default): whether overlapping roles are trimmed or dropped so the CV
  never shows parallel employment; off, every role keeps its own dates.
* ``PUT /api/cv-settings`` replaces them; a ``null`` rule (or one equal to its default)
  goes back to the default, and so does a ``null`` theme. An application's CV edits can pick
  another theme for its CV (``cv_overrides.theme``) and print the picture or not
  (``cv_overrides.photo``).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.models import CVSettings
from app.services.cv_settings import TIMELINE_FIELDS, get_cv_settings, timeline_defaults, timeline_rules
from app.tasks.cv.themes import DEFAULT_THEME, THEMES, check_theme, resolve_theme

router = APIRouter()


class TimelineRules(BaseModel):
    max_entries: int
    min_entries: int
    high_relevance: float
    irrelevant_relevance: float
    min_months: int


class ThemeOut(BaseModel):
    key: str
    label: str
    description: str


class CvSettingsOut(BaseModel):
    consent_text: str
    theme: str
    """Key of the theme CVs are typeset in unless an application's CV edits pick another."""
    themes: list[ThemeOut]
    """Every theme on offer, the default first."""
    trim_overlaps: bool
    """Trim or drop overlapping roles; off: every role keeps its own dates."""
    photo: bool
    """Whether CVs print the profile picture unless an application's CV edits say otherwise."""
    rules: TimelineRules
    """The rules in effect (overrides, or the defaults)."""
    defaults: TimelineRules
    overridden: list[str]
    """Names of the rules that differ from their defaults."""


class CvSettingsIn(BaseModel):
    consent_text: str = ""
    theme: str | None = None
    """``None``: the default theme."""
    photo: bool = False
    max_entries: int | None = Field(default=None, ge=1, le=20)
    min_entries: int | None = Field(default=None, ge=0, le=20)
    high_relevance: float | None = Field(default=None, ge=0, le=1)
    irrelevant_relevance: float | None = Field(default=None, ge=0, le=1)
    min_months: int | None = Field(default=None, ge=0, le=120)
    trim_overlaps: bool = True

    _known_theme = field_validator("theme")(check_theme)


def _out(row: CVSettings, settings: Settings) -> CvSettingsOut:
    return CvSettingsOut(
        consent_text=row.consent_text,
        theme=resolve_theme(row.theme),
        themes=[ThemeOut(key=t.key, label=t.label, description=t.description) for t in THEMES],
        trim_overlaps=row.trim_overlaps,
        photo=row.photo,
        rules=TimelineRules(**timeline_rules(row, settings)),
        defaults=TimelineRules(**timeline_defaults(settings)),
        overridden=[name for name in TIMELINE_FIELDS if getattr(row, name) is not None],
    )


@router.get("", response_model=CvSettingsOut)
def get_cv_settings_route(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CvSettingsOut:
    return _out(get_cv_settings(session), settings)


@router.put("", response_model=CvSettingsOut)
def put_cv_settings(
    payload: CvSettingsIn,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CvSettingsOut:
    defaults = timeline_defaults(settings)
    rule = {name: defaults[name] if getattr(payload, name) is None else getattr(payload, name) for name in TIMELINE_FIELDS}
    if rule["min_entries"] > rule["max_entries"]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Minimum roles cannot exceed maximum roles.")
    if rule["irrelevant_relevance"] > rule["high_relevance"]:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The irrelevant threshold cannot exceed the high-relevance threshold."
        )
    row = get_cv_settings(session)
    row.consent_text = payload.consent_text.strip()
    row.trim_overlaps = payload.trim_overlaps
    row.theme = None if payload.theme in (None, DEFAULT_THEME) else payload.theme
    row.photo = payload.photo
    for name in TIMELINE_FIELDS:
        value = getattr(payload, name)
        setattr(row, name, None if value is None or value == defaults[name] else value)
    session.commit()
    return _out(row, settings)
