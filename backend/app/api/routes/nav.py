"""Counts behind the badges in the app's menu.

``GET /api/nav/counts`` returns, in one cheap request, how many jobs wait in the Jobs inbox
how many applications there are in total and in the interview / offer stages, and how
many entries the work history holds (the onboarding checklist needs at least one). The
frontend polls it, so the badges follow changes made by background tasks (scrapes,
evaluations, the Gmail monitor) as well as those made in the UI. It also lists the
bookmarked applications and interview rounds, which the menu links to.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.routes.jobs import inbox_count
from app.config import Settings, get_settings
from app.db import get_session
from app.models import WorkHistoryEntry
from app.services.applications import (
    application_count,
    bookmarked_applications,
    bookmarked_rounds,
    current_stage_counts,
)
from app.services.work_journal import overdue_role_ids

router = APIRouter()

SHORTLISTED_STATUS = "SHORTLISTED"
INTERVIEW_STATUS = "INTERVIEW"
OFFER_STATUS = "OFFER"


class ApplicationBookmark(BaseModel):
    """A bookmarked application (``#/applications/<application_id>``)."""

    application_id: int
    job_title: str | None
    company: str | None


class InterviewBookmark(BaseModel):
    """A bookmarked interview round (``#/interviews/<application_id>/<event_id>``)."""

    application_id: int
    event_id: int
    number: int
    """Its place among the application's rounds, from 1."""
    title: str
    """The kind of round; may be empty."""
    job_title: str | None
    company: str | None


class NavCounts(BaseModel):
    jobs_inbox: int
    """Undecided relevant jobs (the Jobs inbox)."""
    applications: int
    shortlisted: int
    """Applications whose current state is ``SHORTLISTED`` (not applied yet)."""
    interviews: int
    """Applications whose current state is ``INTERVIEW``."""
    offers: int
    """Applications whose current state is ``OFFER``."""
    work_history: int
    """Entries in the work history (positions, education, certificates)."""
    employment: int
    """Positions held now: started, with no end date."""
    journal_overdue: int
    """Positions held now without a work-journal note for a week (see ``app.services.work_journal``)."""
    application_bookmarks: list[ApplicationBookmark]
    """Newest application first."""
    interview_bookmarks: list[InterviewBookmark]
    """Newest application first, then in round order."""


@router.get("/counts", response_model=NavCounts)
def nav_counts(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> NavCounts:
    stages = current_stage_counts(session)
    return NavCounts(
        jobs_inbox=inbox_count(session, settings.relevant_job_threshold),
        applications=application_count(session),
        shortlisted=stages.get(SHORTLISTED_STATUS, 0),
        interviews=stages.get(INTERVIEW_STATUS, 0),
        offers=stages.get(OFFER_STATUS, 0),
        work_history=session.scalar(select(func.count()).select_from(WorkHistoryEntry)) or 0,
        employment=session.scalar(
            select(func.count())
            .select_from(WorkHistoryEntry)
            .where(
                WorkHistoryEntry.kind == WorkHistoryEntry.KIND_JOB,
                WorkHistoryEntry.date_end.is_(None),
                WorkHistoryEntry.date_start <= date.today(),
            )
        )
        or 0,
        journal_overdue=len(overdue_role_ids(session)),
        application_bookmarks=[
            ApplicationBookmark(application_id=application_id, job_title=title, company=company)
            for application_id, title, company in bookmarked_applications(session)
        ],
        interview_bookmarks=[
            InterviewBookmark(
                application_id=event.application_id,
                event_id=event.id,
                number=number,
                title=event.title or "",
                job_title=parsed.title,
                company=parsed.company.name if parsed.company is not None else None,
            )
            for event, number in bookmarked_rounds(session)
            for parsed in (event.application.job_parse_result,)
        ],
    )
