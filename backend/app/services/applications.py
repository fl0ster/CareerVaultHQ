"""Helpers shared by the applications API."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    HISTORY_STAGE_RANK,
    Application,
    ApplicationEvent,
    ApplicationStatus,
    Company,
    JobDecision,
    JobParseResult,
    WorkHistoryEntry,
)


def set_job_decision(session: Session, job_parse_result_id: int, decision: str) -> JobDecision:
    """Record (or overwrite) the user's decision about a parsed job. Not committed."""
    row = session.scalar(select(JobDecision).where(JobDecision.job_parse_result_id == job_parse_result_id))
    if row is None:
        row = JobDecision(job_parse_result_id=job_parse_result_id, decision=decision)
        session.add(row)
    else:
        row.decision = decision
    return row


def clear_job_decision(session: Session, job_parse_result_id: int) -> None:
    """Forget the user's decision about a parsed job (no-op when there is none). Not committed."""
    row = session.scalar(select(JobDecision).where(JobDecision.job_parse_result_id == job_parse_result_id))
    if row is not None:
        session.delete(row)


def ensure_statuses(session: Session) -> None:
    """Create the default ``ApplicationStatus`` rows that do not exist yet (idempotent;
    existing rows, including edited labels and custom statuses, are left alone)."""
    existing = set(session.scalars(select(ApplicationStatus.key)))
    missing = [
        ApplicationStatus(key=key, label=label, position=i * 10, next_key=next_key or None)
        for i, (key, label, next_key) in enumerate(ApplicationStatus.DEFAULTS)
        if key not in existing
    ]
    if missing:
        session.add_all(missing)
        session.commit()


INTERVIEW_STATUS = "INTERVIEW"
"""State of interview rounds; planned rounds always have it."""
INITIAL_ONLY_STATUS = "SHORTLISTED"
"""Recorded only when the application is created: it cannot be added, removed or switched
to/from afterwards (its note and date can still be edited)."""
APPLIED_STATUS = "APPLIED"
"""Recorded at most once, and only straight after ``SHORTLISTED`` (its current state)."""
REJECTED_STATUS = "REJECTED"
CLOSED_STATUS = "CLOSED"
"""The recruitment was paused, closed or cancelled through no fault of the candidate."""
OFFER_STATUS = "OFFER"
ACCEPTED_STATUS = "ACCEPTED"
"""The offer was accepted. Only recorded by ``accept_offer`` (which also adds the position to
the work history), never as a plain state change."""
DECLINED_STATUS = "DECLINED"
"""The candidate turned the offer down. Only recorded by ``decline_offer``, never as a plain
state change."""
OFFER_DECISIONS = frozenset({ACCEPTED_STATUS, DECLINED_STATUS})
"""Answers to an offer: only recorded by ``accept_offer`` / ``decline_offer``."""
FINAL_STATUSES = frozenset({OFFER_STATUS, ACCEPTED_STATUS, DECLINED_STATUS, REJECTED_STATUS, CLOSED_STATUS})
"""Terminal states: once one is current, no further state can be added (removing it reopens
the application)."""


class EventRejected(Exception):
    """A state change that breaks the application rules. ``kind`` is ``"invalid"`` (the
    request itself is wrong; HTTP 422) or ``"conflict"`` (not allowed in the application's
    current state; HTTP 409)."""

    def __init__(self, message: str, kind: str = "conflict") -> None:
        super().__init__(message)
        self.kind = kind


def status_by_key(session: Session, key: str) -> ApplicationStatus:
    """The ``ApplicationStatus`` row for ``key`` (case-insensitive); ``EventRejected``
    (``invalid``) when there is none."""
    ensure_statuses(session)
    row = session.scalar(select(ApplicationStatus).where(ApplicationStatus.key == key.upper()))
    if row is None:
        raise EventRejected(f"unknown status {key!r}", "invalid")
    return row


def reject_initial_only(key: str) -> None:
    if key.upper() == INITIAL_ONLY_STATUS:
        raise EventRejected(f"{INITIAL_ONLY_STATUS} is only set when the application is created", "invalid")


def reject_offer_decision(key: str) -> None:
    """``ACCEPTED`` / ``DECLINED`` are only set by accepting / declining the offer."""
    key = key.upper()
    if key == ACCEPTED_STATUS:
        raise EventRejected(f"{ACCEPTED_STATUS} is only set by accepting the offer", "invalid")
    if key == DECLINED_STATUS:
        raise EventRejected(f"{DECLINED_STATUS} is only set by declining the offer", "invalid")


def reject_if_final(application: Application) -> None:
    current = application.current_event
    if current is not None and current.status.key in FINAL_STATUSES:
        raise EventRejected(f"application is {current.status.key}; remove that state to record new ones")


def reject_out_of_order(
    application: Application,
    key: str,
    when: datetime | None,
    *,
    event: ApplicationEvent | None = None,
) -> None:
    """``EventRejected`` (``invalid``) when recording ``key`` at ``when`` (or moving
    ``event`` there) would date a state before ``APPLIED``, or ``APPLIED`` after a later
    state. ``SHORTLISTED`` and interview rounds (held or planned) may be dated any time, so
    they are not checked; neither is an unset time."""
    key = key.upper()
    if when is None or key in (INITIAL_ONLY_STATUS, INTERVIEW_STATUS):
        return
    when = _minute(when)
    dated = [e for e in application.history if e is not event and e.occurred_at is not None]
    if key == APPLIED_STATUS:
        shortlisted = next((e for e in dated if e.status.key == INITIAL_ONLY_STATUS), None)
        if shortlisted is not None and when < _minute(shortlisted.occurred_at):
            raise EventRejected(f"{key} cannot be dated before {INITIAL_ONLY_STATUS}", "invalid")
    others = [e for e in dated if e.status.key not in (INITIAL_ONLY_STATUS, INTERVIEW_STATUS)]
    if key == APPLIED_STATUS:
        if any(_minute(e.occurred_at) < when for e in others):
            raise EventRejected(f"{APPLIED_STATUS} cannot be dated after a later state", "invalid")
        return
    applied = next((e for e in others if e.status.key == APPLIED_STATUS), None)
    if applied is not None and when < _minute(applied.occurred_at):
        raise EventRejected(f"a state cannot be dated before {APPLIED_STATUS}", "invalid")


def is_open(application: Application) -> bool:
    """The application has been sent (``APPLIED`` recorded) and has no final state yet."""
    current = application.current_event
    if current is None or current.status.key in FINAL_STATUSES:
        return False
    return any(e.status.key == APPLIED_STATUS for e in application.history)


def record_event(
    session: Session,
    application: Application,
    status_key: str,
    *,
    note: str = "",
    occurred_at: datetime | None = None,
    source: str = ApplicationEvent.SOURCE_MANUAL,
    source_ref: str | None = None,
) -> ApplicationEvent:
    """Record a state change on ``application`` following the application rules (see
    ``app.api.routes.applications``); ``EventRejected`` when they forbid it. The first
    ``INTERVIEW`` only enters the interview stage (a ``stage_entry`` event; planned rounds
    stay planned); later ones hold the first planned round instead of adding one.
    ``APPLIED`` while in ``INTERVIEW`` goes back to ``APPLIED`` (see ``leave_interviews``).
    Not committed."""
    reject_initial_only(status_key)
    reject_offer_decision(status_key)
    reject_if_final(application)
    key = status_key.upper()
    if key == APPLIED_STATUS:
        current = application.current_event
        applied = next((e for e in application.history if e.status.key == APPLIED_STATUS), None)
        if applied is not None and current is not None and current.status.key == INTERVIEW_STATUS:
            leave_interviews(session, application)
            return applied
        if any(e.status.key == APPLIED_STATUS for e in application.events):
            raise EventRejected(f"application is already {APPLIED_STATUS}")
        if current is None or current.status.key != INITIAL_ONLY_STATUS:
            raise EventRejected(f"{APPLIED_STATUS} can only follow {INITIAL_ONLY_STATUS}")
    plan = application.plan
    if occurred_at is not None:
        reject_out_of_order(application, key, occurred_at)
    entering = key == INTERVIEW_STATUS and not any(e.status.key == INTERVIEW_STATUS for e in application.history)
    if key == INTERVIEW_STATUS and plan and not entering:
        # Hold the next planned round instead of adding a new one.
        event = plan[0]
        event.date_only = event.date_only and occurred_at is None
        event.occurred_at = occurred_at or held_at(event)
        event.planned = False
        event.note = note or event.note
        event.source = source
        event.source_ref = source_ref
        session.flush()
        session.expire(application, ["events"])
        return event
    event = ApplicationEvent(
        status=status_by_key(session, key),
        note=note,
        source=source,
        source_ref=source_ref,
        occurred_at=occurred_at or datetime.now(UTC),
        stage_entry=entering,
    )
    # Appended (rather than only added to the session) so ``application.events`` and
    # ``current_event`` stay right for callers that keep using the object.
    application.events.append(event)
    session.flush()
    session.expire(application, ["events"])
    return event


def accept_offer(session: Session, application: Application, start_date: date | None = None) -> WorkHistoryEntry:
    """Accept the application's offer: record ``ACCEPTED`` and add the position to the work
    history, starting on ``start_date`` (or the application's stored ``start_date``, which is
    updated to the one used), seeded with the job's title, company and technologies and
    marked ``PREFILL_QUEUED`` for ``app.tasks.work_history.prefill``. ``EventRejected``
    unless the current state is ``OFFER`` (``conflict``) or when no start date is known
    (``invalid``). Not committed."""
    current = application.current_event
    if current is None or current.status.key != OFFER_STATUS:
        raise EventRejected(f"only an application in {OFFER_STATUS} can be accepted")
    if application.work_entry is not None:
        raise EventRejected("the offer was already added to the work history")
    start = start_date or application.start_date
    if start is None:
        raise EventRejected("a start date is required to accept the offer", "invalid")
    application.start_date = start

    accepted = status_by_key(session, ACCEPTED_STATUS)
    application.events.append(ApplicationEvent(status=accepted, occurred_at=_after(current)))
    parsed = application.job_parse_result
    entry = WorkHistoryEntry(
        date_start=start,
        employer=(parsed.company.name if parsed.company is not None else "") or "Unknown employer",
        role=seeded_role(parsed),
        tech=seeded_tech(parsed),
        application=application,
        prefill_state=WorkHistoryEntry.PREFILL_QUEUED,
    )
    session.add(entry)
    session.flush()
    session.expire(application, ["events"])
    return entry


def decline_offer(session: Session, application: Application, note: str = "") -> ApplicationEvent:
    """Decline the application's offer: record ``DECLINED`` (final) with ``note``.
    ``EventRejected`` (``conflict``) unless the current state is ``OFFER``. Not committed."""
    current = application.current_event
    if current is None or current.status.key != OFFER_STATUS:
        raise EventRejected(f"only an application in {OFFER_STATUS} can be declined")
    event = ApplicationEvent(status=status_by_key(session, DECLINED_STATUS), note=note, occurred_at=_after(current))
    application.events.append(event)
    session.flush()
    session.expire(application, ["events"])
    return event


def _after(offer: ApplicationEvent) -> datetime:
    """When an answer to ``offer`` is recorded: now, but never before the offer (which may
    have been dated ahead), so the answer becomes the current state."""
    return max(datetime.now(UTC), _naive(offer.occurred_at).replace(tzinfo=UTC) + timedelta(minutes=1))


def seeded_role(parsed: JobParseResult) -> str:
    """The role a work-history entry created from ``parsed`` starts with: the job title."""
    return (parsed.title or "").strip()[:256] or "Unknown role"


def seeded_tech(parsed: JobParseResult) -> list[str]:
    """Technology names extracted from the job description, de-duplicated, in order."""
    names: list[str] = []
    for item in parsed.technologies or []:
        name = str(item.get("name") or "").strip() if isinstance(item, dict) else ""
        if name and name.casefold() not in {n.casefold() for n in names}:
            names.append(name)
    return names


def undo_accept(session: Session, application: Application) -> None:
    """Drop the work-history entry created by accepting the offer (when its ``ACCEPTED``
    state is removed). Not committed."""
    entry = application.work_entry
    if entry is not None:
        application.work_entry = None
        session.delete(entry)


def _naive(moment: datetime) -> datetime:
    return moment.replace(tzinfo=None) if moment.tzinfo else moment


def _minute(moment: datetime) -> datetime:
    """Naive, to the minute: the precision the UI's date inputs have."""
    return _naive(moment).replace(second=0, microsecond=0)


def held_at(event: ApplicationEvent) -> datetime:
    """When a planned round being held took place: its scheduled time (any time, even in the
    past), otherwise now."""
    return event.occurred_at or datetime.now(UTC)


def leave_interviews(session: Session, application: Application) -> None:
    """Undo the interview stage: held rounds become planned again (keeping their date as the
    schedule) and the stage entry is deleted. Not committed."""
    for event in list(application.history):
        if event.status.key != INTERVIEW_STATUS:
            continue
        if event.stage_entry:
            application.events.remove(event)
            session.delete(event)
        else:
            event.planned = True
    session.flush()
    session.expire(application, ["events"])


def unapply(session: Session, application: Application) -> None:
    """Take the application back to ``SHORTLISTED``: undo the interview stage
    (``leave_interviews``), then delete every other state (``APPLIED`` and anything after it,
    such as ``OFFER`` or ``REJECTED``; dropping ``ACCEPTED`` also drops its work-history
    entry). Planned rounds are kept. Not committed."""
    leave_interviews(session, application)
    for event in list(application.history):
        if event.status.key == INITIAL_ONLY_STATUS:
            continue
        if event.status.key == ACCEPTED_STATUS:
            undo_accept(session, application)
        application.events.remove(event)
        session.delete(event)
    session.flush()
    session.expire(application, ["events"])


def held_rounds(application: Application) -> list[ApplicationEvent]:
    """Interview rounds that already took place (the stage entry is not one)."""
    return [e for e in application.history if e.status.key == INTERVIEW_STATUS and not e.stage_entry]


def bookmarked_applications(session: Session) -> list[tuple[int, str | None, str | None]]:
    """``(id, job title, company name)`` of the bookmarked applications, newest first."""
    rows = session.execute(
        select(Application.id, JobParseResult.title, Company.name)
        .join(Application.job_parse_result)
        .outerjoin(JobParseResult.company)
        .where(Application.bookmarked.is_(True))
        .order_by(Application.id.desc())
    )
    return [(application_id, title, company) for application_id, title, company in rows]


def bookmarked_rounds(session: Session) -> list[tuple[ApplicationEvent, int]]:
    """The bookmarked interview rounds, each with its number (from 1) among its application's
    rounds: the newest application first, then in round order."""
    applications = session.scalars(
        select(Application)
        .where(Application.events.any(ApplicationEvent.bookmarked.is_(True)))
        .order_by(Application.id.desc())
        .options(
            selectinload(Application.events).joinedload(ApplicationEvent.status),
            joinedload(Application.job_parse_result).joinedload(JobParseResult.company),
        )
    )
    return [
        (event, number)
        for application in applications
        for number, event in enumerate(held_rounds(application) + application.plan, start=1)
        if event.bookmarked
    ]


def set_interview_rounds(session: Session, application: Application, rounds: int, interview: ApplicationStatus) -> None:
    """Add blank planned rounds at the end, or drop them from the end, so the application has
    ``rounds`` interview rounds (held + planned; at least the held ones). Not committed."""
    plan = application.plan
    wanted = max(rounds - len(held_rounds(application)), 0)
    for event in plan[wanted:]:
        application.events.remove(event)
        session.delete(event)
    for _ in range(wanted - len(plan)):
        application.events.append(ApplicationEvent(status=interview, planned=True, occurred_at=None))


def reorder_plan(application: Application, event_ids: list[int]) -> None:
    """Put the planned rounds in the order of ``event_ids`` (every planned round's id, once).
    Planned rounds are ordered by id, so the rounds' contents (title, note, duration,
    schedule, prep sheet and bookmark) move between the existing slots. ``EventRejected`` (``invalid``) when
    ``event_ids`` is not a permutation of the planned rounds. Not committed."""
    plan = application.plan
    by_id = {e.id: e for e in plan}
    if sorted(event_ids) != sorted(by_id):
        raise EventRejected("event_ids must list every planned round exactly once", "invalid")
    fields = ("title", "note", "duration_minutes", "occurred_at", "date_only", "prep_sheet", "bookmarked")
    contents = [[getattr(by_id[i], field) for field in fields] for i in event_ids]
    for slot, values in zip(plan, contents, strict=True):
        for field, value in zip(fields, values, strict=True):
            setattr(slot, field, value)


def plan_parsed_rounds(session: Session, application: Application, parsed: JobParseResult) -> None:
    """Append the interview rounds extracted from the job description
    (``parsed.interview_steps``) to ``application`` as planned ``INTERVIEW`` events, in
    round order, with their titles and durations. No-op when none were extracted. Not
    committed."""
    steps = sorted(parsed.interview_steps or [], key=lambda s: s.get("number") or 0)
    if not steps:
        return
    interview = status_by_key(session, INTERVIEW_STATUS)
    for step in steps:
        application.events.append(
            ApplicationEvent(
                status=interview,
                planned=True,
                occurred_at=None,
                title=str(step.get("title") or "")[:128],
                duration_minutes=step.get("duration_minutes"),
            )
        )


def application_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Application)) or 0


def current_stage_counts(session: Session) -> dict[str, int]:
    """``{status key: applications currently in it}``, counted in SQL.

    An application's current state is its latest held (not planned) event, ordered like
    ``Application.history``: shortlisted, then applied, then the rest by ``occurred_at``
    (undated last), then by id.
    """
    stage = case(HISTORY_STAGE_RANK, value=ApplicationStatus.key, else_=len(HISTORY_STAGE_RANK))
    rank = (
        func.row_number()
        .over(
            partition_by=ApplicationEvent.application_id,
            order_by=(
                stage.desc(),
                ApplicationEvent.occurred_at.is_(None).desc(),
                ApplicationEvent.occurred_at.desc(),
                ApplicationEvent.id.desc(),
            ),
        )
        .label("rank")
    )
    latest = (
        select(ApplicationEvent.status_id, rank)
        .join(ApplicationStatus, ApplicationStatus.id == ApplicationEvent.status_id)
        .where(ApplicationEvent.planned.is_(False))
        .subquery()
    )
    rows = session.execute(
        select(ApplicationStatus.key, func.count())
        .join(latest, latest.c.status_id == ApplicationStatus.id)
        .where(latest.c.rank == 1)
        .group_by(ApplicationStatus.key)
    ).all()
    return dict(rows)


# --------------------------------------------------------------------------- CV edits


def lock_cv_overrides(session: Session, application: Application) -> None:
    """Take the database's write lock and re-read ``application.cv_overrides``, so the change
    made to it before the next commit is based on what is stored now: the API (the user's
    edits) and the worker (a tailoring result) both rewrite the whole column, and without the
    lock the later write silently undoes the other one."""
    if session.get_bind().dialect.name == "sqlite":
        raw = session.connection().connection.dbapi_connection
        # pysqlite opens a transaction only for a write, so one already open holds the lock.
        if not raw.in_transaction:
            raw.execute("BEGIN IMMEDIATE")
        session.refresh(application, ["cv_overrides"])
    else:
        session.refresh(application, ["cv_overrides"], with_for_update=True)


def set_cv_edits(session: Session, application: Application, edits: dict | None, *, clear: bool = False) -> None:
    """Replace the user's CV edits (``CvOverrides.stored()``; ``None``: none left) while the
    tailoring made for moved roles (``tailored``, the server's own) is kept, unless ``clear``
    removes everything. Holds the write lock until the caller commits."""
    lock_cv_overrides(session, application)
    tailored = None if clear else (application.cv_overrides or {}).get("tailored")
    data = dict(edits or {})
    if tailored:
        data["tailored"] = tailored
    application.cv_overrides = data or None


USER_EDITS = ("headline_role", "core_technologies", "summary", "roles", "contexts", "techs")
"""The keys of ``Application.cv_overrides`` the user writes to change what the CV says
(``theme`` and ``photo`` only change how it looks; ``tailored`` is the server's)."""


def has_cv_edits(overrides: dict | None) -> bool:
    """Whether ``overrides`` holds any edit of what the CV says (not just ``theme``, ``photo``
    or ``tailored``)."""
    return any(key in (overrides or {}) for key in USER_EDITS)


def tailoring_queued(application: Application) -> bool:
    """Whether the tailoring of a moved role is still running on the worker."""
    tailored = (application.cv_overrides or {}).get("tailored") or {}
    return any((made or {}).get("status") == TAILOR_QUEUED for by in tailored.values() for made in (by or {}).values())


TAILOR_QUEUED = "queued"
TAILOR_DONE = "done"
TAILOR_FAILED = "failed"
"""``status`` of a ``cv_overrides.tailored`` entry: the worker is on it, its text is there,
or it failed (``error``). Entries from before the worker ran it have no status: done."""


def tailoring_status(application: Application, role_id: int, placement: str) -> str | None:
    """``status`` of the tailoring of a role for ``placement`` (``None``: never asked for)."""
    made = (((application.cv_overrides or {}).get("tailored") or {}).get(str(role_id)) or {}).get(placement)
    return None if made is None else made.get("status", TAILOR_DONE)


def store_tailored(
    session: Session, application: Application, role_id: int, placement: str, made: dict, *, expect: str | None = None
) -> bool:
    """Keep what the tailoring step made of a role for ``placement`` (see ``set_cv_edits``),
    or how far it got (``status``); with ``expect``, only while the stored status is that one.
    Holds the write lock until the caller commits; ``False`` when nothing was stored."""
    lock_cv_overrides(session, application)
    if expect is not None and tailoring_status(application, role_id, placement) != expect:
        return False
    data = dict(application.cv_overrides or {})
    tailored = dict(data.get("tailored") or {})
    tailored[str(role_id)] = {**(tailored.get(str(role_id)) or {}), placement: made}
    data["tailored"] = tailored
    application.cv_overrides = data
    return True
