"""The role categories of the job feed the candidate opts in to (``app.services.job_categories``).

``GET /api/job-categories`` lists every category with its posting count in the job repository,
its fit score for the candidate (``null`` without a work history) and the current selection
(``null`` = never chosen: the Jobs page asks first). The first call after the work history
changed asks Jev for the scores, so it can take a few seconds; later calls use the cache.

``PUT /api/job-categories`` saves the selection (``[]`` = skip: no jobs are ingested). Newly
selected categories start a feed sync right away, so their jobs arrive without waiting for
the scheduler.
"""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from careervault_jobparse.text.role_category import LABELS, ROLE_CATEGORIES
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from rq import Queue
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.integrations.scraper import ScraperClient, ScraperError, get_scraper
from app.queue import get_queue
from app.scheduler.feed import enqueue_feed_sync
from app.services.job_categories import (
    CategoryScores,
    category_scores,
    get_category_settings,
    save_selection,
)
from app.services.openrouter import OpenRouterService, get_openrouter

router = APIRouter()
log = logging.getLogger(__name__)

RoleCategory = Literal[*ROLE_CATEGORIES]  # type: ignore[valid-type]


class CategoryOut(BaseModel):
    key: str
    label: str
    count: int | None = None
    """Postings in the job repository; ``None`` when it could not be reached."""
    score: float | None = None
    """Probability (0-1) that the category fits the candidate; ``None`` without a work history."""


class JobCategoriesOut(BaseModel):
    categories: list[CategoryOut]
    """Every category, in catalogue order (the page sorts them)."""
    selected: list[str] | None
    """Opted-in categories; ``None`` = never chosen, ``[]`` = skipped."""
    has_work_history: bool
    score_error: str | None = None
    """Why the scores are missing although there is a work history (the LLM call failed)."""
    sync_job_id: str | None = None
    """The feed sync started by a ``PUT`` that added categories."""


class JobCategoriesIn(BaseModel):
    selected: list[RoleCategory]


def _out(session: Session, scraper: ScraperClient, scores: CategoryScores) -> JobCategoriesOut:
    try:
        counts: dict[str, int | None] = {c.key: c.count for c in scraper.categories()}
    except ScraperError as exc:
        log.info("Job categories without counts: %s", exc)
        counts = {}
    values = scores.scores or {}
    return JobCategoriesOut(
        categories=[
            CategoryOut(key=key, label=LABELS[key], count=counts.get(key), score=values.get(key)) for key in ROLE_CATEGORIES
        ],
        selected=get_category_settings(session).selected,
        has_work_history=scores.has_work_history,
        score_error=scores.error,
    )


@router.get("", response_model=JobCategoriesOut)
def get_job_categories(
    session: Annotated[Session, Depends(get_session)],
    scraper: Annotated[ScraperClient, Depends(get_scraper)],
    ai_service: Annotated[OpenRouterService, Depends(get_openrouter)],
) -> JobCategoriesOut:
    return _out(session, scraper, category_scores(session, ai_service))


@router.put("", response_model=JobCategoriesOut)
def put_job_categories(
    payload: JobCategoriesIn,
    session: Annotated[Session, Depends(get_session)],
    scraper: Annotated[ScraperClient, Depends(get_scraper)],
    settings: Annotated[Settings, Depends(get_settings)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> JobCategoriesOut:
    """Save the selection; ingest the newly selected categories now."""
    _, added = save_selection(session, list(payload.selected))
    out = _out(session, scraper, category_scores(session, None))
    if added:
        job, _ = enqueue_feed_sync(queue, settings, at_front=True)
        out.sync_job_id = job.id
    return out
