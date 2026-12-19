"""Job applications made for evaluated jobs.

* ``POST /api/applications`` with ``{"job_evaluation_id": ...}`` creates the application
  (``409`` when the job already has one), records its initial state (``SHORTLISTED`` unless
  ``status`` says otherwise, ``null`` for none) and queues a tailored CV for the job and its
  LLM enrichment (``app.tasks.parse.enrich``: interview rounds and technologies). The
  interview rounds parsed from the job description (``job_parse_results.interview_steps``)
  become its planned rounds: right away when already known, otherwise once the enrichment
  finds them.
* ``GET /api/applications`` lists them newest first (``?status=INTERVIEW`` filters by
  current state, ``?q=acme`` by job title or company name); ``GET``/``PATCH``/``DELETE /api/applications/{id}`` work on one.
  ``PATCH`` with ``{"bookmarked": true}`` bookmarks it, for the menu.
* ``POST /api/applications/{id}/events`` records a state change with its own note;
  ``PATCH``/``DELETE /api/applications/{id}/events/{event_id}`` edit or remove one.
  ``SHORTLISTED`` is only recorded at creation: it cannot be added, removed or switched
  to/from later (``422``), though its note and date can be edited. No state can be added
  while the current one is ``OFFER``, ``ACCEPTED``, ``DECLINED``, ``REJECTED`` or ``CLOSED`` (``409``) until
  that state is removed.
  ``APPLIED`` can be recorded once, only while the current state is ``SHORTLISTED`` (``409``).
* Interview rounds: every ``INTERVIEW`` event is a round. ``PATCH /api/applications/{id}``
  with ``{"interview_rounds": 5}`` plans the rounds not held yet as *planned* events
  (``planned_events``, never the current state; ``0`` drops them) whose title, duration,
  schedule and note can be edited like any event. Recording ``INTERVIEW`` fills the first
  planned round; ``PATCH .../events/{id}`` with ``{"planned": false}`` holds a specific one.
  Deleting a planned round drops it; deleting a held one makes it planned again.
  ``PATCH .../events/{id}`` with ``{"bookmarked": true}`` bookmarks a round, for the menu.
  ``PUT .../planned-order`` with ``{"event_ids": [...]}`` reorders the planned rounds. Planned
  rounds stay (not held) while the application is ``OFFER``/``REJECTED``/``CLOSED`` but cannot be held
  then (``409``).
* ``POST /api/applications/{id}/accept`` with ``{"start_date": "2026-01-05"}`` accepts the
  offer of an application in ``OFFER`` (``409`` otherwise): it records ``ACCEPTED`` and adds
  the position to the work history (``work_history_id``) starting on that date, or on the
  application's ``start_date`` (set with ``PATCH``) when none is sent (``422`` without
  either). The entry is pending until it starts and is filled in from the application by
  ``app.tasks.work_history.prefill``. ``ACCEPTED`` cannot be added or switched to/from any
  other way (``422``); removing it deletes that work-history entry again.
* ``POST /api/applications/{id}/decline`` with ``{"note": "..."}`` (optional) declines the
  offer of an application in ``OFFER`` (``409`` otherwise): it records the final state
  ``DECLINED``. Like ``ACCEPTED`` it cannot be added or switched to/from any other way
  (``422``); removing it reopens the offer.
* Career growth: when an application is opened, or its offer card shown, without an assessment
  for the current work history (the UI asks with ``?if_needed=true``, except for rejected and
  closed ones, and for accepted and declined ones that have an outdated one) or reaches
  ``OFFER`` (created in it, or a state added, changed or removed so that it is current) the
  worker assesses its role against the work history
  (``app.tasks.career_growth``): ``career_growth`` is ``queued``, then ``done``
  with a 1-10 score, a verdict and a recommendation (or ``failed``). It is ``outdated`` once
  the work history changes; ``POST /api/applications/{id}/career-growth`` queues it again.
* Prep sheets: the next planned round of an application in ``INTERVIEW`` gets a prep sheet by
  itself once its type (``title``) is set (``app.tasks.interview_prep``), and never a second one.
  ``POST /api/applications/{id}/events/{event_id}/prep-sheet`` queues one for any planned round,
  replacing its sheet (``?if_missing=true``: only if it never had one, or just its missing
  "Watch out for" part): ``409`` for a held round without a sheet
  or one without a type. The round's ``prep_sheet`` is ``queued``, then ``done``
  with its Markdown ``text`` (or ``failed``, keeping the previous text). ``changed`` lists what
  it was made from that is different now, which is when making it again is worth it.
  ``PUT .../prep-sheet/answers`` stores the user's own answer to one of its questions,
  ``PUT .../prep-sheet/questions`` rewords or removes one and ``PUT .../prep-sheet/questions/{id}``
  stores one they added. Making the sheet again drops all of these, and refuses them (``409``)
  until it is done.
* ``technologies``: the job's technologies split into those the work history uses and those
  it does not (``app.services.technologies.match_technologies``).
* ``POST /api/applications/{id}/cv`` generates the CV again: without CV edits
  (``cv_overrides``) the whole pipeline runs; with them they are applied to the last CV the
  pipeline generated for the job, as they are and without any LLM call
  (``app.tasks.cv.generate.apply_overrides``). A CV whose only difference is its look -- the
  theme (``cv_overrides.theme``, else the one in CV settings) or whether it prints the profile
  picture (``cv_overrides.photo``, else CV settings) -- is typeset again the same way: that
  last CV in the new look, without any LLM call.
* Salary, work mode and location: ``parsed_salary`` / ``parsed_work_mode`` are what parsing the job
  found (``job_parse_results``), ``parsed_location`` what its description says
  (``app.services.job_location``); ``PATCH /api/applications/{id}`` with ``salary_override``
  (``{"min", "max", "currency", "period", "gross"}``), ``work_mode_override``
  (``remote`` / ``hybrid`` / ``office``) and/or ``location_override`` (``{"city", "country"}``)
  overrides them for this application (``null`` clears the override, falling back to the parsed
  value again).
* ``GET /api/applications/statuses`` lists the available states;
  ``POST /api/applications/statuses`` adds a custom one.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from rq import Queue
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.routes.cv import (
    BASE_CV_LOAD,
    CvOverrides,
    GeneratedCvOut,
    check_cv_inputs,
    cv_out,
    cv_photo,
    cv_theme,
    enqueue_cv,
    enqueue_tailoring,
    reconcile_cv,
    reconcile_tailoring,
)
from app.config import Settings, get_settings
from app.db import get_session
from app.models import (
    Application,
    ApplicationEvent,
    ApplicationStatus,
    GeneratedCV,
    Job,
    JobDecision,
    JobEvaluation,
    JobParseResult,
    WorkHistoryEntry,
)
from app.queue import get_queue
from app.services.applications import (
    ACCEPTED_STATUS,
    APPLIED_STATUS,
    INTERVIEW_STATUS,
    TAILOR_QUEUED,
    EventRejected,
    accept_offer,
    decline_offer,
    ensure_statuses,
    has_cv_edits,
    held_at,
    held_rounds,
    plan_parsed_rounds,
    record_event,
    reject_if_final,
    reject_initial_only,
    reject_offer_decision,
    reorder_plan,
    set_cv_edits,
    set_interview_rounds,
    set_job_decision,
    status_by_key,
    tailoring_queued,
    tailoring_status,
    unapply,
    undo_accept,
)
from app.services.candidate_profile import (
    current_profile_ids,
    scoring_entries,
    started_positions,
    work_history_id,
    work_history_payload,
)
from app.services.evaluations import newest_evaluations
from app.services.job_location import parsed_location
from app.services.llm_access import llm_available, require_llm
from app.services.relevance import location_excluded, relevance
from app.services.technologies import match_technologies
from app.tasks.career_growth import DONE as CAREER_DONE
from app.tasks.career_growth import FAILED as CAREER_FAILED
from app.tasks.career_growth import QUEUED as CAREER_QUEUED
from app.tasks.career_growth import enqueue_career_growth, is_offer, is_outdated, reconcile_career_growth
from app.tasks.cv.themes import resolve_theme
from app.tasks.interview_prep import DONE as PREP_DONE
from app.tasks.interview_prep import FAILED as PREP_FAILED
from app.tasks.interview_prep import QUEUED as PREP_QUEUED
from app.tasks.interview_prep import WATCH_OUT as PREP_WATCH_OUT
from app.tasks.interview_prep import (
    enqueue_prep_sheet,
    enqueue_upcoming_prep,
    journal_id,
    journal_notes,
    lacks_watch_out,
    prep_changes,
    reconcile_prep_sheets,
)
from app.tasks.parse.enrich import enqueue_enrichment
from app.tasks.work_history import enqueue_prefill

router = APIRouter()

MAX_PAGE_SIZE = 200
MAX_INTERVIEW_ROUNDS = 20
DEFAULT_STATUS = "SHORTLISTED"


# --------------------------------------------------------------------------- models


class StatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    label: str
    position: int
    next_key: str | None = None
    """Default next state (``key``), if any."""


class StatusCreate(BaseModel):
    key: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    label: str | None = Field(default=None, max_length=128)
    position: int | None = None

    @field_validator("key")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()


class PrepSourcesOut(BaseModel):
    """What the model was given to make a prep sheet from."""

    cv_lines: int
    """Lines of the application's CV; 0 without a finished one."""
    posting: bool
    """The posting has a description."""
    journal_notes: int


MAX_OWN_QUESTIONS = 100

PrepSection = Literal["likely", "probes", "ask"]
"""The round's likely questions, those about the CV, or those to ask the interviewers (no answer)."""


class OwnQuestionIn(BaseModel):
    section: PrepSection
    question: str = Field(max_length=1000)
    """Blank removes the question."""
    answer: str = Field(default="", max_length=10_000)


class OwnQuestionOut(BaseModel):
    """A question the user added to a prep sheet."""

    id: str
    section: PrepSection
    question: str
    answer: str = ""


class PrepAnswerIn(BaseModel):
    question: str = Field(min_length=1, max_length=5000)
    """The question as the sheet's ``text`` has it."""
    answer: str = Field(max_length=10_000)
    """Blank goes back to the sheet's own answer."""


class PrepQuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=5000)
    """The question as the sheet's ``text`` has it."""
    wording: str = Field(max_length=1000)
    """Blank removes the question."""


class PrepSheetOut(BaseModel):
    """The prep sheet of a planned interview round (``app.tasks.interview_prep``)."""

    status: Literal["queued", "done", "failed"]
    round_type: str | None = None
    """The round type the current ``text`` was made for."""
    text: str | None = None
    """Markdown; kept while a new sheet is queued or after one failed."""
    edited: bool = False
    """The user changed ``text`` since it was made (possible in earlier versions)."""
    replacing: bool = False
    """A new sheet is being made, which will drop every edit: until then none is taken. Not while only
    the "Watch out for" part is being added."""
    sources: PrepSourcesOut | None = None
    """``None`` for a sheet made before they were recorded."""
    changed: list[Literal["round", "cv", "posting", "history", "journal", "unknown"]] = []
    """What is different since it was made (``interview_prep.prep_changes``)."""
    answers: dict[str, str] = {}
    """The user's own answers to the questions in ``text``, by question; shown instead of its. Also
    their wording of those to ask, when stored by an earlier version."""
    questions: dict[str, str] = {}
    """The user's own wording of the questions in ``text``, by the original; blank for one they
    removed."""
    own_questions: list[OwnQuestionOut] = []
    """Questions the user added, oldest first."""
    error: str | None = None
    """Why the last attempt failed (``failed`` only)."""
    generated_at: datetime | None = None


class EventOut(BaseModel):
    id: int
    status: StatusOut
    note: str
    title: str = ""
    """Kind of interview round."""
    duration_minutes: int | None = None
    occurred_at: datetime | None
    """When it happened; for a planned round the optional scheduled time."""
    source: Literal["manual", "gmail"] = "manual"
    """``gmail`` when the state was recorded automatically by the Gmail rejection monitor."""
    stage_entry: bool = False
    """The ``INTERVIEW`` state that entered the interview stage; not a round."""
    prep_sheet: PrepSheetOut | None = None
    """The round's prep sheet; ``None`` when never made."""
    bookmarked: bool = False
    """The round is bookmarked: the menu links to it (``GET /api/nav/counts``)."""
    created_at: datetime


class ApplicationJobOut(BaseModel):
    id: int
    """``jobs.id``"""
    title: str | None
    company: str | None
    company_id: str | None = None
    """``companies.id`` of the hiring company, when it was resolved."""
    company_notes: str | None = None
    """The company's own notes (shared by every application to it); ``None`` without a company."""
    company_tag: str | None = None
    """The company's tag (``Company.TAGS``), if any."""
    link: str
    source: str


class ApplicationEvaluationOut(BaseModel):
    id: int
    candidate_profile_id: int
    relevance: float
    """``match_probability`` on the [-1, 1] display scale (see ``relevance``)."""
    outdated: bool = False
    """Scored against an earlier work history; ``POST /api/jobs/{job_id}/rescore`` scores
    the job again."""
    explanation: str | None = None
    """Why the job scored like this, once generated by ``POST /api/jobs/{job_id}/explanation``."""
    growth_reach: int | None = None
    """Career-growth level (0-4, ``CandidateDetails.growth_reach``) the job was scored with;
    ``None`` for scores made before the setting existed."""
    work_mode_excluded: bool = False
    """The job's work mode is unchecked in the personal details."""
    location_excluded: bool = False
    """The posting does not accept candidates from the country in the personal details."""


SalaryPeriod = Literal["hour", "day", "week", "month", "year"]
WorkMode = Literal["remote", "hybrid", "office"]


class SalaryIn(BaseModel):
    """A salary entered by the user; any field may be left out (``None``: unknown)."""

    min: float | None = Field(default=None, ge=0)
    max: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    period: SalaryPeriod | None = None
    gross: bool | None = None

    @field_validator("currency")
    @classmethod
    def _upper(cls, value: str | None) -> str | None:
        value = (value or "").strip().upper()
        return value or None

    def stored(self) -> dict | None:
        """The JSON kept in ``Application.salary_override`` (``None`` when nothing is set)."""
        if self.min is not None and self.max is not None and self.min > self.max:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "salary min is above max")
        data = self.model_dump()
        return data if any(v is not None for v in data.values()) else None


class SalaryOut(BaseModel):
    min: float | None = None
    max: float | None = None
    currency: str | None = None
    period: str | None = None
    gross: bool | None = None
    raw: str | None = None
    """The text the salary was parsed from (parsed salaries only)."""


class JobLocation(BaseModel):
    """Where a job is; either may be blank."""

    model_config = ConfigDict(str_strip_whitespace=True)

    city: str = Field(default="", max_length=256)
    country: str = Field(default="", max_length=128)
    """By its English name, as in the personal details."""


class TechnologyMatchOut(BaseModel):
    matched: list[str]
    """The job's technologies the work history uses."""
    missing: list[str]
    """The job's technologies absent from the work history."""


class CareerGrowthOut(BaseModel):
    """The LLM's assessment of the role as a career move (``app.tasks.career_growth``)."""

    status: Literal["queued", "done", "failed"]
    score: int | None = None
    """1 (a step back) to 10 (a strong step up)."""
    verdict: str | None = None
    """``Strong step up`` / ``Step up`` / ``Sideways`` / ``Step back`` /
    ``Overemployment opportunity`` (no step up, but a good second role held simultaneously)."""
    recommendation: str | None = None
    """A short recommendation addressed to the user."""
    error: str | None = None
    """Why the last assessment failed (``failed`` only)."""
    generated_at: datetime | None = None
    outdated: bool = False
    """The result was made against an earlier work history."""


class ApplicationOut(BaseModel):
    id: int
    notes: str
    created_at: datetime
    updated_at: datetime
    status: StatusOut | None
    """Current state (that of the latest event); ``None`` when no state was recorded."""
    events: list[EventOut]
    """State history, oldest first (planned rounds left out)."""
    planned_events: list[EventOut] = []
    """Interview rounds planned but not held yet, in round order."""
    job: ApplicationJobOut
    evaluation: ApplicationEvaluationOut | None
    """The job's *newest* score (a re-score replaces the one the application was created
    from); ``None`` when the job has none left."""
    cv: GeneratedCvOut | None
    start_date: date | None = None
    """Agreed start date of the offered position, if known."""
    work_history_id: int | None = None
    """The work-history entry created by accepting the offer."""
    parsed_salary: SalaryOut | None = None
    """Salary found by parsing the job (``None`` when none was found)."""
    salary_override: SalaryOut | None = None
    """Salary entered for this application, replacing ``parsed_salary``."""
    parsed_work_mode: str | None = None
    """``remote`` / ``hybrid`` / ``office`` found by parsing the job, if any."""
    work_mode_override: str | None = None
    """Work mode entered for this application, replacing ``parsed_work_mode``."""
    parsed_location: JobLocation | None = None
    """Where the job's description says it is, if it does."""
    location_override: JobLocation | None = None
    """Location entered for this application, replacing ``parsed_location``; blank when cleared."""
    cv_overrides: CvOverrides | None = None
    """The user's edits to how this application's CV is generated (used by the next one)."""
    technologies: TechnologyMatchOut | None = None
    """The job's technologies split by whether the work history uses them; ``None`` when they
    were not extracted (yet)."""
    career_growth: CareerGrowthOut | None = None
    """The career-growth assessment of the role, queued when the application is
    opened without a current one or reaches ``OFFER``; ``None`` when never assessed."""
    bookmarked: bool = False
    """The application is bookmarked: the menu links to it (``GET /api/nav/counts``)."""


class ApplicationPage(BaseModel):
    items: list[ApplicationOut]
    total: int
    offset: int
    limit: int
    has_more: bool


class ApplicationCreate(BaseModel):
    job_evaluation_id: int
    status: str | None = DEFAULT_STATUS
    """Initial state key; ``null`` records no state."""
    status_note: str = ""
    notes: str = ""


class ApplicationUpdate(BaseModel):
    notes: str | None = None
    interview_rounds: int | None = Field(default=None, ge=0, le=MAX_INTERVIEW_ROUNDS)
    """Number of interview rounds, held + planned (``0`` drops the planned ones)."""
    start_date: date | None = None
    """Only applied when sent; ``null`` clears it."""
    salary_override: SalaryIn | None = None
    """Only applied when sent; ``null`` (or all fields empty) clears it."""
    work_mode_override: WorkMode | None = None
    """Only applied when sent; ``null`` clears it."""
    location_override: JobLocation | None = None
    """Only applied when sent; ``null`` clears it. Both fields blank hide the parsed location."""
    cv_overrides: CvOverrides | None = None
    """Replaces the CV edits when sent; ``null`` (or all fields empty) removes them."""
    bookmarked: bool | None = None
    """Bookmarks the application, or removes its bookmark."""


class AcceptOffer(BaseModel):
    start_date: date | None = None
    """Start of the position; the application's ``start_date`` when omitted."""


class DeclineOffer(BaseModel):
    note: str = ""
    """Why the offer was declined (the note of the ``DECLINED`` state)."""


def _to_utc(value: datetime | None) -> datetime | None:
    """SQLite drops the offset, so every stored timestamp is UTC; naive input is UTC."""
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class EventCreate(BaseModel):
    status: str
    note: str = ""
    occurred_at: datetime | None = None

    _utc = field_validator("occurred_at")(_to_utc)


class EventUpdate(BaseModel):
    status: str | None = None
    note: str | None = None
    occurred_at: datetime | None = None
    """Only applied when sent; ``null`` clears the schedule of a planned round."""
    title: str | None = Field(default=None, max_length=128)
    duration_minutes: int | None = Field(default=None, ge=0, le=24 * 60)
    """Only applied when sent; ``null`` clears it."""
    planned: Literal[False] | None = None
    """``false`` marks a planned round as held."""
    bookmarked: bool | None = None
    """Bookmarks an interview round, or removes its bookmark."""

    _utc = field_validator("occurred_at")(_to_utc)


# --------------------------------------------------------------------------- helpers


def _query():
    return select(Application).options(
        joinedload(Application.job_parse_result).joinedload(JobParseResult.job).joinedload(Job.source),
        joinedload(Application.job_parse_result).joinedload(JobParseResult.company),
        joinedload(Application.generated_cv).options(BASE_CV_LOAD),
        selectinload(Application.events).joinedload(ApplicationEvent.status),
        selectinload(Application.work_entry),
    )


def _get_or_404(session: Session, application_id: int) -> Application:
    application = session.scalar(_query().where(Application.id == application_id))
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown application")
    return application


def _http_error(exc: EventRejected) -> HTTPException:
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if exc.kind == "invalid" else status.HTTP_409_CONFLICT
    return HTTPException(code, str(exc))


def _status_or_422(session: Session, key: str) -> ApplicationStatus:
    try:
        return status_by_key(session, key)
    except EventRejected as exc:
        raise _http_error(exc) from exc


def _reject_fixed_status(key: str) -> None:
    """``SHORTLISTED``, ``ACCEPTED`` and ``DECLINED`` cannot be switched to or from."""
    try:
        reject_initial_only(key)
        reject_offer_decision(key)
    except EventRejected as exc:
        raise _http_error(exc) from exc


def _being_replaced(sheet: dict) -> bool:
    return sheet.get("status") == PREP_QUEUED and sheet.get("part") != PREP_WATCH_OUT


def _prep_sheet_out(sheet: dict | None, changed: list[str]) -> PrepSheetOut | None:
    if not sheet or sheet.get("status") not in (PREP_QUEUED, PREP_DONE, PREP_FAILED):
        return None
    return PrepSheetOut(
        status=sheet["status"],
        round_type=sheet.get("round_type"),
        text=sheet.get("text"),
        edited=bool(sheet.get("edited")),
        replacing=_being_replaced(sheet),
        sources=sheet.get("sources"),
        changed=changed,
        answers=sheet.get("answers") or {},
        questions=sheet.get("questions") or {},
        own_questions=sheet.get("own_questions") or [],
        error=sheet.get("error") if sheet["status"] == PREP_FAILED else None,
        generated_at=sheet.get("generated_at"),
    )


def _event_out(e: ApplicationEvent, prep_changed: list[str]) -> EventOut:
    return EventOut(
        id=e.id,
        status=StatusOut.model_validate(e.status),
        note=e.note or "",
        title=e.title or "",
        duration_minutes=e.duration_minutes,
        occurred_at=e.occurred_at,
        source=e.source or ApplicationEvent.SOURCE_MANUAL,
        stage_entry=bool(e.stage_entry),
        prep_sheet=_prep_sheet_out(e.prep_sheet, prep_changed),
        bookmarked=bool(e.bookmarked),
        created_at=e.created_at,
    )


def _reject_if_final(application: Application) -> None:
    try:
        reject_if_final(application)
    except EventRejected as exc:
        raise _http_error(exc) from exc


def _scores(session: Session, applications: list[Application]) -> dict[int, ApplicationEvaluationOut]:
    """``{application id: score}``: the newest evaluation of each application's job."""
    newest = newest_evaluations(session, [a.job_parse_result_id for a in applications])
    if not newest:
        return {}
    current_ids = current_profile_ids(session)
    threshold = get_settings().relevant_job_threshold
    scores = {}
    for application in applications:
        evaluation = newest.get(application.job_parse_result_id)
        if evaluation is not None:
            scores[application.id] = ApplicationEvaluationOut(
                id=evaluation.id,
                candidate_profile_id=evaluation.candidate_profile_id,
                relevance=relevance(evaluation.match_probability, threshold),
                outdated=evaluation.candidate_profile_id not in current_ids,
                explanation=evaluation.explanation,
                growth_reach=evaluation.growth_reach,
                work_mode_excluded=evaluation.work_mode_excluded,
                location_excluded=location_excluded(
                    evaluation.location_probability, get_settings().location_match_threshold
                ),
            )
    return scores


@dataclass(frozen=True, slots=True)
class _HistoryContext:
    """What the work history contributes to every application: computed once per request."""

    tech: list[list[str]]
    """Technologies of every entry that counts toward scoring (``effective_tech``), for the
    job's technology match."""
    work_history_id: str | None
    """Hash of the work history (``candidate_profile.work_history_id``), to tell whether a
    career-growth assessment is outdated."""
    journal_id: Callable[[], str]
    """Hash of the journal notes prep sheets are made from, read once and only if asked for."""


def _history_context(session: Session) -> _HistoryContext:
    # One query for both: the entries that started already, like the profile's work history
    # (an accepted offer's pending position does not count as experience yet).
    entries = scoring_entries(session)
    return _HistoryContext(
        tech=[e.effective_tech for e in entries],
        work_history_id=work_history_id(work_history_payload(entries)),
        journal_id=cache(lambda: journal_id(journal_notes(session))),
    )


def _career_growth_out(assessment: dict | None, current_work_history_id: str | None) -> CareerGrowthOut | None:
    if not assessment or assessment.get("status") not in (CAREER_QUEUED, CAREER_DONE, CAREER_FAILED):
        return None
    return CareerGrowthOut(
        status=assessment["status"],
        score=assessment.get("score"),
        verdict=assessment.get("verdict"),
        recommendation=assessment.get("recommendation"),
        error=assessment.get("error") if assessment["status"] == CAREER_FAILED else None,
        generated_at=assessment.get("generated_at"),
        outdated=assessment.get("score") is not None and is_outdated(assessment, current_work_history_id),
    )


def _to_out(
    application: Application,
    request: Request,
    session: Session,
    queue: Queue,
    scores: dict[int, ApplicationEvaluationOut] | None = None,
    history: _HistoryContext | None = None,
) -> ApplicationOut:
    """``scores`` (see ``_scores``) and ``history`` (see ``_history_context``) let a list
    compute them once for every application."""
    if scores is None:
        scores = _scores(session, [application])
    if history is None:
        history = _history_context(session)
    parsed = application.job_parse_result
    job = parsed.job
    place = parsed_location(parsed.description)
    current = application.current_event
    cv = None
    # Loaded by ``_query()``; its job is the application's own, already in the session.
    if (cv_row := application.generated_cv) is not None:
        reconcile_cv(session, queue, cv_row)
        cv = cv_out(cv_row, request)
    reconcile_tailoring(session, queue, application)
    reconcile_career_growth(session, queue, application)
    reconcile_prep_sheets(session, queue, application)
    match = match_technologies(parsed.technologies, history.tech) if parsed.technologies is not None else None
    return ApplicationOut(
        id=application.id,
        notes=application.notes or "",
        created_at=application.created_at,
        updated_at=application.updated_at,
        status=StatusOut.model_validate(current.status) if current else None,
        events=[_event_out(e, []) for e in application.history],
        planned_events=[
            _event_out(e, prep_changes(session, application, e, history.work_history_id, history.journal_id))
            for e in application.plan
        ],
        job=ApplicationJobOut(
            id=job.id,
            title=parsed.title,
            company=parsed.company.name if parsed.company is not None else None,
            company_id=parsed.company.id if parsed.company is not None else None,
            company_notes=(parsed.company.notes or "") if parsed.company is not None else None,
            company_tag=parsed.company.tag if parsed.company is not None else None,
            link=job.link,
            source=job.source.key,
        ),
        evaluation=scores.get(application.id),
        cv=cv,
        start_date=application.start_date,
        work_history_id=application.work_entry.id if application.work_entry is not None else None,
        parsed_salary=SalaryOut.model_validate(parsed.salary) if parsed.salary else None,
        salary_override=SalaryOut.model_validate(application.salary_override) if application.salary_override else None,
        parsed_work_mode=parsed.work_mode,
        work_mode_override=application.work_mode_override,
        parsed_location=JobLocation(city=place[0], country=place[1]) if place else None,
        location_override=(
            JobLocation.model_validate(application.location_override) if application.location_override else None
        ),
        cv_overrides=CvOverrides.model_validate(application.cv_overrides) if application.cv_overrides else None,
        technologies=TechnologyMatchOut(matched=match.matched, missing=match.missing) if match is not None else None,
        career_growth=_career_growth_out(application.career_growth, history.work_history_id),
        bookmarked=bool(application.bookmarked),
    )


def _reload_out(session: Session, application_id: int, request: Request, queue: Queue) -> ApplicationOut:
    session.expire_all()
    return _to_out(_get_or_404(session, application_id), request, session, queue)


def _queue_automatic_work(session: Session, queue: Queue, settings: Settings, application_id: int) -> None:
    """After a committed change of states or rounds: queue the career-growth assessment when the
    application is (now) in ``OFFER`` and has none for the current work history yet, or the prep
    sheet of its next interview round when that never had one."""
    session.expire_all()
    application = _get_or_404(session, application_id)
    if is_offer(application):
        enqueue_career_growth(session, queue, application, settings)
    enqueue_upcoming_prep(session, application, settings, queue)


# --------------------------------------------------------------------------- statuses


@router.get("/statuses", response_model=list[StatusOut])
def list_statuses(session: Annotated[Session, Depends(get_session)]) -> list[StatusOut]:
    """Available application states in display order."""
    ensure_statuses(session)
    rows = session.scalars(select(ApplicationStatus).order_by(ApplicationStatus.position, ApplicationStatus.id)).all()
    return [StatusOut.model_validate(r) for r in rows]


@router.post("/statuses", response_model=StatusOut, status_code=status.HTTP_201_CREATED)
def create_status(payload: StatusCreate, session: Annotated[Session, Depends(get_session)]) -> StatusOut:
    """Add a custom state (``409`` when the key exists). Listed last unless ``position``
    is given."""
    ensure_statuses(session)
    if session.scalar(select(ApplicationStatus).where(ApplicationStatus.key == payload.key)):
        raise HTTPException(status.HTTP_409_CONFLICT, "status already exists")
    position = payload.position
    if position is None:
        position = (session.scalar(select(func.max(ApplicationStatus.position))) or 0) + 10
    row = ApplicationStatus(
        key=payload.key,
        label=(payload.label or "").strip() or payload.key.replace("_", " ").title(),
        position=position,
    )
    session.add(row)
    session.commit()
    return StatusOut.model_validate(row)


# --------------------------------------------------------------------------- applications


@router.post("", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Create an application for an evaluated job and queue a CV for it.

    ``404`` for an unknown evaluation, ``409`` when the job already has an application,
    ``400`` when a CV cannot be generated (no work history / candidate name). When the
    queue is down the application is still created and its CV is reported ``failed``.
    """
    evaluation = session.get(JobEvaluation, payload.job_evaluation_id)
    if evaluation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown job evaluation")
    existing = session.scalar(
        select(Application.id).where(Application.job_parse_result_id == evaluation.job_parse_result_id)
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"application #{existing} already exists for this job")
    initial = _status_or_422(session, payload.status) if payload.status else None
    check_cv_inputs(session)

    application = Application(
        job_parse_result_id=evaluation.job_parse_result_id,
        job_evaluation_id=evaluation.id,
        notes=payload.notes,
    )
    if initial is not None:
        application.events.append(ApplicationEvent(status=initial, note=payload.status_note))
    plan_parsed_rounds(session, application, evaluation.job_parse_result)
    session.add(application)
    set_job_decision(session, evaluation.job_parse_result_id, JobDecision.ACCEPTED)
    session.commit()

    # The costlier LLM extractions (interview rounds, technologies) only run for a
    # shortlisted job; the task plans the rounds on this application when it finds them.
    enqueue_enrichment(queue, settings, evaluation.job_parse_result)
    cv = enqueue_cv(session, queue, settings, evaluation.job_parse_result)
    application.generated_cv_id = cv.id
    session.commit()
    _queue_automatic_work(session, queue, settings, application.id)
    return _reload_out(session, application.id, request, queue)


def _matches(application: Application, needle: str) -> bool:
    parsed = application.job_parse_result
    company = parsed.company.name if parsed.company is not None else None
    return any(needle in (text or "").casefold() for text in (parsed.title, company))


@router.get("", response_model=ApplicationPage)
def list_applications(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    status_key: Annotated[str | None, Query(alias="status")] = None,
    exclude_status: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> ApplicationPage:
    """Applications newest first (by creation); ``status`` keeps those whose current state matches,
    ``exclude_status`` (comma-separated) drops those in any of the listed states,
    ``q`` those whose job title or company name contains it (case-insensitive)."""
    # shortcut: filters and pages in Python over every application; move to SQL if users keep thousands.
    applications = session.scalars(_query().order_by(Application.id.desc())).unique().all()
    if status_key:
        key = status_key.upper()
        applications = [a for a in applications if a.current_event and a.current_event.status.key == key]
    if exclude_status:
        excluded = {k.strip().upper() for k in exclude_status.split(",") if k.strip()}
        applications = [a for a in applications if not (a.current_event and a.current_event.status.key in excluded)]
    needle = (q or "").strip().casefold()
    if needle:
        applications = [a for a in applications if _matches(a, needle)]
    page = applications[offset : offset + limit]
    scores = _scores(session, page)
    history = _history_context(session)
    return ApplicationPage(
        items=[_to_out(a, request, session, queue, scores, history) for a in page],
        total=len(applications),
        offset=offset,
        limit=limit,
        has_more=offset + len(page) < len(applications),
    )


@router.get("/{application_id}", response_model=ApplicationOut)
def get_application(
    application_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    return _to_out(_get_or_404(session, application_id), request, session, queue)


@router.patch("/{application_id}", response_model=ApplicationOut)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    """Replace the application's notes, its start date, its salary / work mode / location
    overrides, its bookmark and/or its number of interview rounds (``422`` when fewer than the rounds already held)."""
    application = _get_or_404(session, application_id)
    if payload.notes is not None:
        application.notes = payload.notes
    if payload.bookmarked is not None:
        application.bookmarked = payload.bookmarked
    if "start_date" in payload.model_fields_set:
        application.start_date = payload.start_date
    if "salary_override" in payload.model_fields_set:
        application.salary_override = payload.salary_override.stored() if payload.salary_override else None
    if "work_mode_override" in payload.model_fields_set:
        application.work_mode_override = payload.work_mode_override
    if "location_override" in payload.model_fields_set:
        application.location_override = payload.location_override.model_dump() if payload.location_override else None
    if "cv_overrides" in payload.model_fields_set:
        edits = payload.cv_overrides
        set_cv_edits(session, application, edits.stored() if edits else None, clear=edits is None)
    if payload.interview_rounds is not None:
        held = len(held_rounds(application))
        if 0 < payload.interview_rounds < held:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{held} interview round(s) already held")
        interview = _status_or_422(session, INTERVIEW_STATUS)
        set_interview_rounds(session, application, payload.interview_rounds, interview)
    session.commit()
    return _reload_out(session, application_id, request, queue)


class PlannedOrder(BaseModel):
    event_ids: list[int]
    """Every planned round's id, in the new round order."""


@router.put("/{application_id}/planned-order", response_model=ApplicationOut)
def reorder_planned_rounds(
    application_id: int,
    payload: PlannedOrder,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Reorder the planned interview rounds (``422`` unless ``event_ids`` lists each of them
    once; ``409`` once the application is final)."""
    application = _get_or_404(session, application_id)
    _reject_if_final(application)
    try:
        reorder_plan(application, payload.event_ids)
    except EventRejected as exc:
        raise _http_error(exc) from exc
    session.commit()
    _queue_automatic_work(session, queue, settings, application_id)
    return _reload_out(session, application_id, request, queue)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(application_id: int, session: Annotated[Session, Depends(get_session)]) -> Response:
    """Delete the application and its state history (the generated CV is kept)."""
    session.delete(_get_or_404(session, application_id))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{application_id}/accept", response_model=ApplicationOut)
def accept_application_offer(
    application_id: int,
    payload: AcceptOffer,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    """Accept the offer: record ``ACCEPTED``, add the position to the work history and queue
    filling it in from the application (see the module docstring)."""
    application = _get_or_404(session, application_id)
    try:
        entry = accept_offer(session, application, payload.start_date)
    except EventRejected as exc:
        raise _http_error(exc) from exc
    session.commit()
    enqueue_prefill(session, queue, entry)
    return _reload_out(session, application_id, request, queue)


@router.post("/{application_id}/decline", response_model=ApplicationOut)
def decline_application_offer(
    application_id: int,
    payload: DeclineOffer,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    """Decline the offer: record the final ``DECLINED`` state (see the module docstring)."""
    application = _get_or_404(session, application_id)
    try:
        decline_offer(session, application, payload.note)
    except EventRejected as exc:
        raise _http_error(exc) from exc
    session.commit()
    return _reload_out(session, application_id, request, queue)


@router.post("/{application_id}/cv", response_model=ApplicationOut)
def regenerate_cv(
    application_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Queue a new CV for the application's job and attach it: the whole pipeline without
    CV edits, else the edits applied to the last CV the pipeline generated for the job. Without
    edits but in another look (theme or picture) than the current CV's, that last CV is
    typeset in it instead.

    ``409`` while the current one is still being generated, while a moved role is still being
    tailored, or when there are edits but no CV to apply them to."""
    application = _get_or_404(session, application_id)
    current = application.generated_cv
    if current is not None:
        reconcile_cv(session, queue, current)
        if current.status in (GeneratedCV.STATUS_QUEUED, GeneratedCV.STATUS_RUNNING):
            raise HTTPException(status.HTTP_409_CONFLICT, f"generation is {current.status}")
    check_cv_inputs(session)
    base = None
    last_pipeline_cv = (
        select(GeneratedCV)
        .where(
            GeneratedCV.job_parse_result_id == application.job_parse_result_id,
            GeneratedCV.base_cv_id.is_(None),
            GeneratedCV.status == GeneratedCV.STATUS_FINISHED,
        )
        .order_by(GeneratedCV.id.desc())
    )
    if has_cv_edits(application.cv_overrides):
        if tailoring_queued(application):
            raise HTTPException(status.HTTP_409_CONFLICT, "a moved role is still being tailored")
        base = session.scalar(last_pipeline_cv)
        if base is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "no generated CV to apply your edits to; remove your edits to generate a new one",
            )
    elif (
        current is not None
        and current.status == GeneratedCV.STATUS_FINISHED
        and not has_cv_edits(current.overrides)
        and (
            resolve_theme(current.theme) != cv_theme(session, application.cv_overrides)
            or bool(current.photo) != cv_photo(session, application.cv_overrides)
        )
    ):
        # Only the look changed (and no edits were just removed, which asks for a fresh CV):
        # the last CV the pipeline made, typeset in the new look.
        base = session.scalar(last_pipeline_cv)
    cv = enqueue_cv(session, queue, settings, application.job_parse_result, application.cv_overrides, base)
    application.generated_cv_id = cv.id
    session.commit()
    return _reload_out(session, application_id, request, queue)


@router.post("/{application_id}/career-growth", response_model=ApplicationOut, status_code=status.HTTP_202_ACCEPTED)
def reassess_career_growth(
    application_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
    if_needed: bool = False,
) -> ApplicationOut:
    """Queue the career-growth assessment, whatever the application's status (again: this
    retries a failed or outdated one). ``202`` with ``career_growth`` ``queued``; asking again
    while one is queued changes nothing, and neither does ``if_needed`` unless the
    application has no assessment or a finished one that is outdated (a failed one is left for
    the user to retry).

    ``409`` when the work history is empty, ``503`` while the LLM is unavailable (no key, allowance used up)."""
    application = _get_or_404(session, application_id)
    growth = application.career_growth
    if if_needed and growth:
        history = _history_context(session)
        if growth.get("status") != CAREER_DONE or not is_outdated(growth, history.work_history_id):
            return _to_out(application, request, session, queue, history=history)
    if not started_positions(session):
        raise HTTPException(status.HTTP_409_CONFLICT, "add your work history first")
    require_llm(session, settings)
    enqueue_career_growth(session, queue, application, settings, force=True)
    return _reload_out(session, application_id, request, queue)


class TailorRole(BaseModel):
    work_history_id: int
    placement: Literal["main", "early"]


@router.post("/{application_id}/cv/tailor", response_model=ApplicationOut, status_code=status.HTTP_202_ACCEPTED)
def tailor_cv_role(
    application_id: int,
    payload: TailorRole,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Queue the CV's tailoring step for one role the user moved (to ``main`` / ``early``),
    so the CV Settings show its description and technologies before the CV is regenerated;
    the next CV prints the result. ``202`` with the role's ``cv_overrides.tailored`` entry
    ``queued``: poll the application until it is ``done`` (or ``failed``).

    ``404`` for an unknown position, ``503`` while the LLM is unavailable; asking again while
    one is queued changes nothing."""
    application = _get_or_404(session, application_id)
    position = session.get(WorkHistoryEntry, payload.work_history_id)
    if position is None or position.kind != WorkHistoryEntry.KIND_JOB:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"unknown position {payload.work_history_id}")
    require_llm(session, settings)
    if tailoring_status(application, payload.work_history_id, payload.placement) != TAILOR_QUEUED:
        enqueue_tailoring(session, queue, settings, application, payload.work_history_id, payload.placement)
    return _reload_out(session, application_id, request, queue)


# --------------------------------------------------------------------------- events


def _event_or_404(application: Application, event_id: int) -> ApplicationEvent:
    for event in application.events:
        if event.id == event_id:
            return event
    raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown application event")


@router.post("/{application_id}/events", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def add_event(
    application_id: int,
    payload: EventCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Record a state change; it becomes the current state unless ``occurred_at`` puts it
    before a later one (an outcome always comes after the rounds, whatever its date).
    Reaching ``OFFER`` queues the career-growth assessment."""
    application = _get_or_404(session, application_id)
    try:
        record_event(session, application, payload.status, note=payload.note, occurred_at=payload.occurred_at)
    except EventRejected as exc:
        raise _http_error(exc) from exc
    session.commit()
    _queue_automatic_work(session, queue, settings, application_id)
    return _reload_out(session, application_id, request, queue)


@router.patch("/{application_id}/events/{event_id}", response_model=ApplicationOut)
def update_event(
    application_id: int,
    event_id: int,
    payload: EventUpdate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Change a recorded state's note, date, status, title or duration, or (``planned:
    false``) mark a planned round as held; omitted fields are kept. Dates are not checked: they may
    be out of order or in the future."""
    application = _get_or_404(session, application_id)
    event = _event_or_404(application, event_id)
    sent = payload.model_fields_set
    if payload.bookmarked and (event.status.key != INTERVIEW_STATUS or event.stage_entry):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "only an interview round can be bookmarked")
    if payload.status is not None and payload.status.upper() != event.status.key:
        if event.planned:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "a planned round is always INTERVIEW")
        _reject_fixed_status(event.status.key)
        _reject_fixed_status(payload.status)
        if payload.status.upper() == APPLIED_STATUS and any(e.status.key == APPLIED_STATUS for e in application.events):
            raise HTTPException(status.HTTP_409_CONFLICT, "application is already APPLIED")
        event.status = _status_or_422(session, payload.status)
    if payload.note is not None:
        event.note = payload.note
    if "occurred_at" in sent and (payload.occurred_at is not None or event.planned):
        event.occurred_at = payload.occurred_at  # null only clears a planned round's schedule
    if payload.title is not None:
        event.title = payload.title.strip()
    if "duration_minutes" in sent:
        event.duration_minutes = payload.duration_minutes or None
    if payload.bookmarked is not None:
        event.bookmarked = payload.bookmarked
    if payload.planned is False and event.planned:
        _reject_if_final(application)
        event.occurred_at = held_at(event)
        event.planned = False
    session.commit()
    _queue_automatic_work(session, queue, settings, application_id)
    return _reload_out(session, application_id, request, queue)


@router.post(
    "/{application_id}/events/{event_id}/prep-sheet", response_model=ApplicationOut, status_code=status.HTTP_202_ACCEPTED
)
def make_prep_sheet(
    application_id: int,
    event_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
    if_missing: bool = False,
) -> ApplicationOut:
    """Queue the prep sheet of a planned interview round, or of a held one that has a sheet (again:
    it replaces the previous one once made). ``202`` with the round's ``prep_sheet`` ``queued``; asking again while one is
    queued changes nothing, and neither does ``if_missing`` for a round that has (had) one,
    except that a sheet without its "Watch out for" part gets that, once.

    ``409`` for a held round without a sheet, a round without a type (``title``) or an empty work history,
    ``503`` while the LLM is unavailable (no key, allowance used up)."""
    application = _get_or_404(session, application_id)
    event = _event_or_404(application, event_id)
    if if_missing and event.prep_sheet:
        if lacks_watch_out(event) and llm_available(session, settings):
            enqueue_prep_sheet(session, queue, application, event, settings, part=PREP_WATCH_OUT)
            return _reload_out(session, application_id, request, queue)
        return _to_out(application, request, session, queue)
    if not event.planned and not (event.prep_sheet or {}).get("text"):
        raise HTTPException(status.HTTP_409_CONFLICT, "only an upcoming round can be prepared for")
    if not (event.title or "").strip():
        raise HTTPException(status.HTTP_409_CONFLICT, "set the round type first")
    if not started_positions(session):
        raise HTTPException(status.HTTP_409_CONFLICT, "add your work history first")
    require_llm(session, settings)
    enqueue_prep_sheet(session, queue, application, event, settings)
    return _reload_out(session, application_id, request, queue)


def _written_sheet_or_409(event: ApplicationEvent) -> dict:
    """The round's sheet, to be edited: not while a new one is being made, which would drop the edit
    (its "Watch out for" part is only added to it)."""
    sheet = event.prep_sheet or {}
    if not sheet.get("text"):
        raise HTTPException(status.HTTP_409_CONFLICT, "this round has no prep sheet")
    if _being_replaced(sheet):
        raise HTTPException(status.HTTP_409_CONFLICT, "a new prep sheet is being made")
    return sheet


def _sheet_with_question_or_409(event: ApplicationEvent, question: str) -> dict:
    sheet = _written_sheet_or_409(event)
    if question not in sheet["text"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "the prep sheet no longer has this question")
    return sheet


@router.put("/{application_id}/events/{event_id}/prep-sheet/answers", response_model=ApplicationOut)
def set_prep_answer(
    application_id: int,
    event_id: int,
    payload: PrepAnswerIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    """Store the user's own answer to a question of the round's prep sheet; a blank one goes back to
    the sheet's. ``409`` when the sheet does not have the question (it was made again)."""
    event = _event_or_404(_get_or_404(session, application_id), event_id)
    sheet = _sheet_with_question_or_409(event, payload.question)
    answers = {q: a for q, a in (sheet.get("answers") or {}).items() if q != payload.question}
    if payload.answer.strip():
        answers[payload.question] = payload.answer.strip()
    event.prep_sheet = {**sheet, "answers": answers}
    session.commit()
    return _reload_out(session, application_id, request, queue)


@router.put("/{application_id}/events/{event_id}/prep-sheet/questions", response_model=ApplicationOut)
def set_prep_question(
    application_id: int,
    event_id: int,
    payload: PrepQuestionIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    """Store the user's wording of a question of the round's prep sheet (also of one to ask the
    interviewers); a blank one removes it. ``409`` when the sheet does not have the question (it was
    made again)."""
    event = _event_or_404(_get_or_404(session, application_id), event_id)
    sheet = _sheet_with_question_or_409(event, payload.question)
    questions = {**(sheet.get("questions") or {}), payload.question: payload.wording.strip()}
    event.prep_sheet = {**sheet, "questions": questions}
    session.commit()
    return _reload_out(session, application_id, request, queue)


@router.put("/{application_id}/events/{event_id}/prep-sheet/questions/{question_id}", response_model=ApplicationOut)
def set_own_question(
    application_id: int,
    event_id: int,
    question_id: Annotated[str, Path(max_length=64)],
    payload: OwnQuestionIn,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> ApplicationOut:
    """Add a question of the user's own to the round's prep sheet, or change the one with this id
    (the client picks it, so sending it twice adds it once); a blank question removes it."""
    event = _event_or_404(_get_or_404(session, application_id), event_id)
    sheet = _written_sheet_or_409(event)
    own = list(sheet.get("own_questions") or [])
    at = next((i for i, q in enumerate(own) if q["id"] == question_id), len(own))
    question = payload.question.strip()
    own[at : at + 1] = (
        [{"id": question_id, "section": payload.section, "question": question, "answer": payload.answer.strip()}]
        if question
        else []
    )
    if len(own) > MAX_OWN_QUESTIONS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"a round can have {MAX_OWN_QUESTIONS} questions of your own")
    event.prep_sheet = {**sheet, "own_questions": own}
    session.commit()
    return _reload_out(session, application_id, request, queue)


@router.delete("/{application_id}/events/{event_id}", response_model=ApplicationOut)
def delete_event(
    application_id: int,
    event_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationOut:
    """Remove a state; a held interview round becomes a planned one again instead. Removing
    ``APPLIED`` takes the application back to ``SHORTLISTED`` (``unapply``: held rounds
    become planned, every later state is deleted); removing ``ACCEPTED`` also deletes the
    work-history entry accepting the offer created."""
    application = _get_or_404(session, application_id)
    event = _event_or_404(application, event_id)
    try:
        reject_initial_only(event.status.key)
    except EventRejected as exc:
        raise _http_error(exc) from exc
    if event.status.key == INTERVIEW_STATUS and not event.planned and not event.stage_entry:
        event.planned = True
    elif event.status.key == APPLIED_STATUS:
        unapply(session, application)
    else:
        if event.status.key == ACCEPTED_STATUS and not any(
            e.status.key == ACCEPTED_STATUS for e in application.history if e is not event
        ):
            undo_accept(session, application)
        session.delete(event)
    session.commit()
    _queue_automatic_work(session, queue, settings, application_id)
    return _reload_out(session, application_id, request, queue)
