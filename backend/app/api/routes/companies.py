"""Companies of jobs and of the work history (see ``app.services.companies``). A company's
id is the deterministic key of its name (``company_key``, e.g. ``cd-projekt-red``).

``GET /api/companies/{id}?jobs_limit=10`` returns a company with how many parsed jobs
reference it and its latest parsed jobs.
``PATCH /api/companies/{id}`` with ``{"notes": "..."}`` and/or ``{"tag": "favourite" | null}``
updates the company's notes / tag (one of ``Company.TAGS``);
``{"filtered_out": true}`` keeps the company's jobs out of the jobs inbox ("To decide").
``GET /api/companies?q=...`` suggests companies by name, for a field that names one.
``GET /api/companies/application-stats`` counts each company's applications by outcome.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import (
    Application,
    ApplicationEvent,
    ApplicationStatus,
    Company,
    Job,
    JobParseResult,
    WorkHistoryEntry,
)
from app.services.companies import company_by_id, company_key, resolve_career_companies

router = APIRouter()

MAX_COMPANY_JOBS = 100
MAX_SUGGESTIONS = 100


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    """``company_key`` of the name, e.g. ``cd-projekt-red``."""
    name: str
    notes: str = ""
    tag: str | None = None
    """One of ``Company.TAGS`` or ``None``."""
    filtered_out: bool = False
    """The company's jobs are kept out of the jobs inbox."""
    created_at: datetime
    updated_at: datetime
    job_count: int = 0
    """Parsed jobs (``job_parse_results``) pointing at this company."""


class CompanyJobOut(BaseModel):
    """A parsed job of the company, newest parse first."""

    job_id: int
    parse_result_id: int
    link: str
    source: str
    title: str | None = None
    parsed_at: datetime


class CompanyFull(CompanyOut):
    jobs: list[CompanyJobOut]
    """Up to ``jobs_limit`` parsed jobs, most recently parsed first (``job_count`` has the
    total)."""


class CompanySuggestion(BaseModel):
    id: str
    name: str
    tag: str | None = None
    exact: bool = False
    """The text searched for names this company (same ``company_key``)."""


class CompanyUpdate(BaseModel):
    """Only the fields present in the body are changed; ``"tag": null`` clears the tag."""

    notes: str | None = None
    tag: str | None = None
    filtered_out: bool | None = None

    @field_validator("tag")
    @classmethod
    def _known_tag(cls, value: str | None) -> str | None:
        if value is not None and value not in Company.TAGS:
            raise ValueError(f"must be one of {', '.join(Company.TAGS)} or null")
        return value

    @model_validator(mode="after")
    def _something_to_update(self) -> CompanyUpdate:
        if not self.model_fields_set & {"notes", "tag", "filtered_out"}:
            raise ValueError("nothing to update: send notes, tag and/or filtered_out")
        if "notes" in self.model_fields_set and self.notes is None:
            raise ValueError("notes cannot be null")
        if "filtered_out" in self.model_fields_set and self.filtered_out is None:
            raise ValueError("filtered_out cannot be null")
        return self


def _to_out(company: Company, job_count: int | None) -> CompanyOut:
    out = CompanyOut.model_validate(company)
    out.job_count = job_count or 0
    out.notes = company.notes or ""
    return out


def _job_count(session: Session, company_id: str) -> int:
    return (
        session.scalar(select(func.count()).select_from(JobParseResult).where(JobParseResult.company_id == company_id)) or 0
    )


APPLICATION_OUTCOMES = ("APPLIED", "INTERVIEW", "GHOSTED", "REJECTED", "OFFER", "DECLINED")
"""Buckets of ``GET /application-stats``, from least to most decisive."""

CAREER = "CAREER"
"""Bucket of ``GET /application-stats`` counting the positions held at the company (the
work history), next to the application outcomes."""


def _outcome(keys: set[str]) -> str | None:
    """The bucket of an application that went through the states ``keys``: ``DECLINED`` if
    the candidate turned its offer down, else ``OFFER`` if it got one (accepted or not), else
    ``REJECTED`` if rejected, else ``GHOSTED`` if ghosted (never heard back), else
    ``INTERVIEW`` if interviewed, else ``APPLIED`` if applied;
    ``None`` (not counted) otherwise, e.g. only shortlisted."""
    for key in reversed(APPLICATION_OUTCOMES):
        if key in keys:
            return key
    return None


@router.get("/application-stats", response_model=dict[str, dict[str, int]])
def application_stats(session: Annotated[Session, Depends(get_session)]) -> dict[str, dict[str, int]]:
    """``{company_id: {outcome: count}}`` over every application to a resolved company,
    each counted once in its most decisive outcome (see ``_outcome``), plus ``CAREER``: the
    positions in the work history at the company. Zero counts and companies without any
    are left out."""
    rows = session.execute(
        select(JobParseResult.company_id, Application.id, ApplicationStatus.key)
        .join(Application, Application.job_parse_result_id == JobParseResult.id)
        .join(ApplicationEvent, ApplicationEvent.application_id == Application.id)
        .join(ApplicationStatus, ApplicationStatus.id == ApplicationEvent.status_id)
        .where(JobParseResult.company_id.is_not(None), ApplicationEvent.planned.is_(False))
    ).all()
    states: dict[tuple[str, int], set[str]] = {}
    for company_id, application_id, key in rows:
        states.setdefault((company_id, application_id), set()).add(key)
    stats: dict[str, dict[str, int]] = {}
    for (company_id, _), keys in states.items():
        outcome = _outcome(keys)
        if outcome is not None:
            counts = stats.setdefault(company_id, {})
            counts[outcome] = counts.get(outcome, 0) + 1
    # Only the columns the resolution reads (not the long context / tech of each entry).
    positions = session.execute(
        select(WorkHistoryEntry.id, WorkHistoryEntry.kind, WorkHistoryEntry.employer).where(
            WorkHistoryEntry.kind == WorkHistoryEntry.KIND_JOB
        )
    ).all()
    for company in resolve_career_companies(session, positions).values():
        counts = stats.setdefault(company.id, {})
        counts[CAREER] = counts.get(CAREER, 0) + 1
    return stats


@router.get("", response_model=list[CompanySuggestion])
def suggest_companies(
    session: Annotated[Session, Depends(get_session)],
    q: Annotated[str, Query(max_length=256)] = "",
    limit: Annotated[int, Query(ge=1, le=MAX_SUGGESTIONS)] = 30,
) -> list[CompanySuggestion]:
    """Companies whose name contains ``q`` (any case, accents and punctuation), the closest
    matches first: the company ``q`` names, then names starting with it, then names with a word
    starting with it. Among equals, and without ``q``, the companies the user dealt with (tagged,
    applied to or worked at) come first, then by name."""
    text = q.strip()
    key = company_key(text)
    query = select(Company)
    order = []
    if text:
        matches = [func.lower(Company.name).contains(text.lower(), autoescape=True)]
        if key is not None:
            matches.append(Company.id.contains(key, autoescape=True))
            order.append(
                case(
                    (Company.id == key, 0),
                    (Company.id.startswith(key, autoescape=True), 1),
                    (Company.id.contains(f"-{key}", autoescape=True), 2),
                    else_=3,
                )
            )
        query = query.where(or_(*matches))
    dealt_with = or_(Company.tag.is_not(None), Company.id.in_(application_stats(session)))
    order += [case((dealt_with, 0), else_=1), func.lower(Company.name), Company.id]
    found = session.scalars(query.order_by(*order).limit(limit))
    return [CompanySuggestion(id=c.id, name=c.name, tag=c.tag, exact=c.id == key) for c in found]


@router.get("/{company_id}", response_model=CompanyFull)
def get_company(
    company_id: str,
    session: Annotated[Session, Depends(get_session)],
    jobs_limit: Annotated[int, Query(ge=0, le=MAX_COMPANY_JOBS)] = 10,
) -> CompanyFull:
    """A single company with its ``jobs_limit`` latest jobs."""
    company = company_by_id(session, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown company")
    job_count = _job_count(session, company.id)
    latest = session.execute(
        select(JobParseResult, Job)
        .join(Job, Job.id == JobParseResult.job_id)
        .where(JobParseResult.company_id == company.id)
        .order_by(JobParseResult.parsed_at.desc(), JobParseResult.id.desc())
        .limit(jobs_limit)
    ).all()
    return CompanyFull(
        **_to_out(company, job_count).model_dump(),
        jobs=[
            CompanyJobOut(
                job_id=job.id,
                parse_result_id=parsed.id,
                link=job.link,
                source=job.source.key,
                title=parsed.title,
                parsed_at=parsed.parsed_at,
            )
            for parsed, job in latest
        ],
    )


@router.patch("/{company_id}", response_model=CompanyOut)
def update_company(
    company_id: str,
    payload: CompanyUpdate,
    session: Annotated[Session, Depends(get_session)],
) -> CompanyOut:
    """Change the company's notes, tag and/or filtered-out flag."""
    company = company_by_id(session, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown company")
    if "notes" in payload.model_fields_set:
        company.notes = payload.notes
    if "tag" in payload.model_fields_set:
        company.tag = payload.tag
    if "filtered_out" in payload.model_fields_set:
        company.filtered_out = payload.filtered_out
    session.commit()
    return _to_out(company, _job_count(session, company.id))
