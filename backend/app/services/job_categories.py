"""Opt-in role categories of the job feed (``job_category_settings``, one row per tenant).

The job repository files every posting under one ``careervault_jobparse.text.role_category``
key. The candidate picks the categories they want on the Jobs page; only those postings
are ingested (``app.tasks.ingest``). Until they pick, or after they skip, nothing is.

Each category gets a fit score: one Jev decision (``llm_calls.JOB_CATEGORY_FIT``) with a
yes/no question per category, judged on the work history and the LLM-written candidate
profile. Scores are cached against the work history's hash (``work_history_id``) and
computed again only once it changes. With no work history there are no scores.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from careervault_jobparse.text.role_category import LABELS, OTHER, ROLE_CATEGORIES
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import llm_calls
from app.models import JobCategorySettings
from app.services.candidate_profile import latest_profile, scoring_entries, work_history_id, work_history_payload
from app.services.openrouter import OpenRouterError, OpenRouterService

log = logging.getLogger(__name__)


def get_category_settings(session: Session) -> JobCategorySettings:
    """The settings row, created (nothing chosen, no scores) on first use."""
    row = session.scalar(select(JobCategorySettings))
    if row is None:
        row = JobCategorySettings()
        session.add(row)
        session.commit()
    return row


def selected_categories(session: Session) -> list[str]:
    """The categories to ingest, in catalogue order; empty when none were chosen (or skipped)."""
    row = session.scalar(select(JobCategorySettings))
    chosen = set(row.selected or ()) if row is not None else set()
    return [key for key in ROLE_CATEGORIES if key in chosen]


def save_selection(session: Session, selected: list[str]) -> tuple[JobCategorySettings, list[str]]:
    """Store ``selected`` (known keys, catalogue order). Returns the row and the categories
    that were not selected before (they need a sync to be backfilled). Committed."""
    row = get_category_settings(session)
    before = set(row.selected or ())
    chosen = [key for key in ROLE_CATEGORIES if key in set(selected)]
    row.selected = chosen
    session.commit()
    return row, [key for key in chosen if key not in before]


def _question(key: str) -> dict[str, Any]:
    if key == OTHER:
        field = "a field none of the usual office, tech and creative categories cover (e.g. logistics, healthcare, trades)"
    else:
        field = f"the field '{LABELS[key]}'"
    return {
        "type": "noul",
        "instructions": (
            f"Would jobs in {field} be relevant for this candidate? Judge from the kinds of work in the "
            "candidate's work history and profile: the roles they held, their responsibilities, technologies, "
            "education and certificates. A field the candidate works in, or one their experience transfers to "
            "directly, is relevant; a field unrelated to everything in their history is not."
        ),
        "criteria": {
            "true": "The candidate's experience is in this field or transfers to it directly; such jobs are worth showing.",
            "false": "Nothing in the candidate's history points to this field; such jobs would be noise for them.",
        },
    }


QUESTIONS: dict[str, dict[str, Any]] = {key: _question(key) for key in ROLE_CATEGORIES}
"""One ``noul`` question per category, named by its key."""


@dataclass
class CategoryScores:
    scores: dict[str, float] | None
    """Probability per category key; ``None`` with no work history or when scoring failed."""
    has_work_history: bool
    error: str | None = None


def category_scores(session: Session, service: OpenRouterService | None) -> CategoryScores:
    """The fit scores for the current work history: the cached ones when it has not changed,
    else a new Jev decision (stored). ``service=None`` only reads the cache. A failed call
    is logged and reported as ``error``; the cache is left as it was."""
    payload = work_history_payload(scoring_entries(session))
    key = work_history_id(payload)
    if key is None:
        return CategoryScores(scores=None, has_work_history=False)
    row = get_category_settings(session)
    if row.scores_key == key and row.scores:
        return CategoryScores(scores=dict(row.scores), has_work_history=True)
    if service is None:
        return CategoryScores(scores=None, has_work_history=True)

    state: dict[str, Any] = {"work_history": payload}
    profile = latest_profile(session)
    if profile is not None and profile.work_history_id == key and profile.content:
        state["candidate_profile"] = profile.content
    try:
        decision = service.decide(state=state, questions=QUESTIONS, call=llm_calls.JOB_CATEGORY_FIT)
        scores = {category: round(decision.noul(category), 4) for category in ROLE_CATEGORIES}
    except OpenRouterError as exc:
        log.warning("Scoring the job categories failed: %s", exc)
        return CategoryScores(scores=None, has_work_history=True, error=str(exc) or type(exc).__name__)
    row.scores, row.scores_key = scores, key
    session.commit()
    return CategoryScores(scores=scores, has_work_history=True)
