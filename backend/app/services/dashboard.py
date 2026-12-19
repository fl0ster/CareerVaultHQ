"""Numbers behind the Dashboard, all counted in SQL.

Each query returns either one row of aggregates or a bounded handful of rows; no
application, event or job is loaded into Python to be counted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Literal

from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.models import Application, ApplicationEvent, ApplicationStatus, Company, JobEvaluation, JobParseResult
from app.schemas.dashboard import DashboardStats, DayCount, Flow, FlowKind, FlowLink, FlowNode, UpcomingRound
from app.services.applications import (
    ACCEPTED_STATUS,
    APPLIED_STATUS,
    CLOSED_STATUS,
    DECLINED_STATUS,
    FINAL_STATUSES,
    INITIAL_ONLY_STATUS,
    INTERVIEW_STATUS,
    OFFER_STATUS,
    REJECTED_STATUS,
    application_count,
    current_stage_counts,
)
from app.services.relevance import relevant_condition

DAYS = 14
"""Days shown by the daily jobs widget, today included."""
UPCOMING_LIMIT = 5

# An application "reached" a stage when it went through that state or one only reachable
# after it (an offer implies interviews, a rejection implies having applied, ...).
REACHED_APPLIED = (APPLIED_STATUS, INTERVIEW_STATUS, OFFER_STATUS, ACCEPTED_STATUS, DECLINED_STATUS, REJECTED_STATUS)
REACHED_INTERVIEW = (INTERVIEW_STATUS, OFFER_STATUS, ACCEPTED_STATUS, DECLINED_STATUS)
REACHED_OFFER = (OFFER_STATUS, ACCEPTED_STATUS, DECLINED_STATUS)


@dataclass(frozen=True)
class Outcomes:
    """How many applications reached each stage up to interviewing and where the others
    stopped; past that, ``interview_outcomes`` splits them by round."""

    total: int
    applied: int
    responded: int
    """Applied and heard back: interviewed (or further) or rejected."""
    interviewed: int
    applied_rejected: int
    """Rejected without an interview."""
    applied_closed: int


def _held_state_flags():
    """One row per application with held events: 0/1 flags for the states it went through
    and ``rounds``, its held interview rounds (the stage entry is not one)."""

    def went_through(*keys: str):
        return func.max(case((ApplicationStatus.key.in_(keys), 1), else_=0))

    return (
        select(
            went_through(*REACHED_APPLIED).label("applied"),
            went_through(*REACHED_INTERVIEW).label("interview"),
            went_through(*REACHED_OFFER).label("offer"),
            went_through(ACCEPTED_STATUS).label("accepted"),
            went_through(DECLINED_STATUS).label("declined"),
            went_through(REJECTED_STATUS).label("rejected"),
            went_through(CLOSED_STATUS).label("closed"),
            func.sum(
                case((and_(ApplicationStatus.key == INTERVIEW_STATUS, ApplicationEvent.stage_entry.is_(False)), 1), else_=0)
            ).label("rounds"),
        )
        .select_from(ApplicationEvent)
        .join(ApplicationStatus, ApplicationStatus.id == ApplicationEvent.status_id)
        .where(ApplicationEvent.planned.is_(False))
        .group_by(ApplicationEvent.application_id)
        .subquery()
    )


def _count_where(*conditions: ColumnElement[bool]) -> ColumnElement[int]:
    return func.coalesce(func.sum(case((and_(*conditions), 1), else_=0)), 0)


def application_outcomes(session: Session) -> Outcomes:
    f = _held_state_flags().c
    row = session.execute(
        select(
            _count_where(f.applied == 1),
            _count_where(f.applied == 1, or_(f.interview == 1, f.rejected == 1)),
            _count_where(f.interview == 1),
            _count_where(f.applied == 1, f.interview == 0, f.rejected == 1),
            _count_where(f.applied == 1, f.interview == 0, f.rejected == 0, f.closed == 1),
        )
    ).one()
    return Outcomes(application_count(session), *row)


RoundOutcome = Literal["accepted", "declined", "offer", "rejected", "closed", "waiting"]


def interview_outcomes(session: Session) -> dict[tuple[int, RoundOutcome], int]:
    """``{(interview rounds held, where the application stopped): count}`` over applications
    that reached the interview stage. Entering the stage counts as at least one round, so an
    offer or rejection logged without rounds still has a round to come from."""
    f = _held_state_flags().c
    rounds = case((f.rounds < 1, 1), else_=f.rounds)
    outcome = case(
        (f.accepted == 1, "accepted"),
        (and_(f.offer == 1, f.declined == 1), "declined"),
        (f.offer == 1, "offer"),
        (f.rejected == 1, "rejected"),
        (f.closed == 1, "closed"),
        else_="waiting",
    )
    rows = session.execute(select(rounds, outcome, func.count()).where(f.interview == 1).group_by(rounds, outcome)).all()
    return {(int(r), o): n for r, o, n in rows}


def daily_jobs(
    session: Session, now: datetime, *, threshold: float, location_threshold: float, days: int = DAYS
) -> list[DayCount]:
    """Jobs per UTC day of their first evaluation, the last ``days`` days, oldest first, with
    how many of them are relevant by their newest evaluation. One aggregate row, two columns
    per day."""
    today = now.astimezone(UTC).date()
    starts = [today - timedelta(days=i) for i in range(days - 1, -1, -1)]
    bounds = [datetime.combine(day, time(), tzinfo=UTC) for day in [*starts, starts[-1] + timedelta(days=1)]]

    per_job = (
        select(func.min(JobEvaluation.created_at).label("first_at"), func.max(JobEvaluation.id).label("newest_id"))
        .group_by(JobEvaluation.job_parse_result_id)
        .subquery()
    )
    newest = aliased(JobEvaluation)
    relevant = case((relevant_condition(newest, threshold, location_threshold), 1), else_=0).label("relevant")
    jobs = (
        select(per_job.c.first_at.label("at"), relevant)
        .join(newest, newest.id == per_job.c.newest_id)
        .where(per_job.c.first_at >= bounds[0])
        .subquery()
    )
    at = jobs.c.at
    columns = []
    for start, end in zip(bounds, bounds[1:], strict=False):
        columns += [_count_where(at >= start, at < end), _count_where(at >= start, at < end, jobs.c.relevant == 1)]
    counts = session.execute(select(*columns)).one()
    return [DayCount(day=day, evaluated=counts[2 * i], relevant=counts[2 * i + 1]) for i, day in enumerate(starts)]


def upcoming_rounds(session: Session, now: datetime, limit: int = UPCOMING_LIMIT) -> list[UpcomingRound]:
    """The next scheduled (planned, dated, not past) interview rounds, soonest first. The
    round number is the held interviews plus the round's place among the planned ones."""
    held = aliased(ApplicationEvent)
    planned_before = aliased(ApplicationEvent)
    held_interviews = (
        select(func.count())
        .select_from(held)
        .join(ApplicationStatus, ApplicationStatus.id == held.status_id)
        .where(
            held.application_id == ApplicationEvent.application_id,
            held.planned.is_(False),
            held.stage_entry.is_(False),
            ApplicationStatus.key == INTERVIEW_STATUS,
        )
        .scalar_subquery()
    )
    place_in_plan = (
        select(func.count())
        .select_from(planned_before)
        .where(
            planned_before.application_id == ApplicationEvent.application_id,
            planned_before.planned.is_(True),
            planned_before.id <= ApplicationEvent.id,
        )
        .scalar_subquery()
    )
    rows = session.execute(
        select(
            ApplicationEvent.application_id,
            ApplicationEvent.id,
            ApplicationEvent.title,
            ApplicationEvent.occurred_at,
            ApplicationEvent.date_only,
            (held_interviews + place_in_plan).label("round"),
            JobParseResult.title,
            Company.name,
        )
        .join(Application, Application.id == ApplicationEvent.application_id)
        .join(JobParseResult, JobParseResult.id == Application.job_parse_result_id)
        .outerjoin(Company, Company.id == JobParseResult.company_id)
        .where(
            ApplicationEvent.planned.is_(True),
            or_(
                ApplicationEvent.occurred_at >= now,
                # Dated at noon, so it is upcoming until its day ends.
                and_(ApplicationEvent.date_only.is_(True), ApplicationEvent.occurred_at >= now - timedelta(hours=12)),
            ),
        )
        .order_by(ApplicationEvent.occurred_at, ApplicationEvent.id)
        .limit(limit)
    ).all()
    return [
        UpcomingRound(
            application_id=app_id,
            event_id=event_id,
            job_title=job_title,
            company=company,
            title=title or "",
            round=round_number,
            scheduled_at=_as_utc(scheduled_at),
            date_only=date_only,
        )
        for app_id, event_id, title, scheduled_at, date_only, round_number, job_title, company in rows
    ]


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


OFFER_OUTCOMES: list[tuple[RoundOutcome, str, FlowKind]] = [
    ("accepted", "Accepted", "accepted"),
    ("offer", "Deciding", "pending"),
    ("declined", "Declined", "drop"),
]
ENDS: list[tuple[RoundOutcome, str, FlowKind]] = [
    ("rejected", "Rejected", "rejected"),
    ("closed", "Closed", "drop"),
]


def _round_label(n: int) -> str:
    """``1st Round``, ``2nd Round``, ...: an ordinal, so the count after the label reads apart."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix} Round"


def build_flow(o: Outcomes, rounds: dict[tuple[int, RoundOutcome], int]) -> Flow:
    """The Sankey graph from applications through each interview round to where every
    application stopped. Offers from every round meet in one Offer node after the last
    round, which splits into accepted, deciding and declined; rejections and closures after
    applying meet in one Rejected and one Closed node in the last column."""
    # (column of the source, source, target, target label, target kind, count)
    steps: list[tuple[int, str, str, str, FlowKind, int]] = [
        (1, "applied", "round:1", _round_label(1), "stage", o.interviewed),
        (
            1,
            "applied",
            "applied:waiting",
            "Awaiting reply",
            "pending",
            o.applied - o.interviewed - o.applied_rejected - o.applied_closed,
        ),
    ]
    total = {outcome: sum(n for (_, o_), n in rounds.items() if o_ == outcome) for outcome, _, _ in OFFER_OUTCOMES}
    last_round = max((r for r, _ in rounds), default=0)
    # Steps name the column of their source: the last round's column feeds Offer, and the
    # shared ends sit in the last column (Offer's outcomes, or right after the last round).
    offer_source = last_round + 1
    end_source = offer_source + 1 if sum(total.values()) else offer_source
    for outcome, label, kind in ENDS:
        after_applying = o.applied_rejected if outcome == "rejected" else o.applied_closed
        steps.append((end_source, "applied", outcome, label, kind, after_applying))
    for r in range(1, last_round + 1):
        source = f"round:{r}"
        deeper = sum(n for (held, _), n in rounds.items() if held > r)
        offered = sum(rounds.get((r, outcome), 0) for outcome, _, _ in OFFER_OUTCOMES)
        steps.append((r + 1, source, f"round:{r + 1}", _round_label(r + 1), "stage", deeper))
        steps.append((offer_source, source, "offer", "Offer", "stage", offered))
        steps.append((r + 1, source, f"{source}:waiting", "In process", "pending", rounds.get((r, "waiting"), 0)))
        for outcome, label, kind in ENDS:
            steps.append((end_source, source, outcome, label, kind, rounds.get((r, outcome), 0)))
    for outcome, label, kind in OFFER_OUTCOMES:
        steps.append((offer_source + 1, "offer", f"offer:{outcome}", label, kind, total[outcome]))

    nodes: dict[str, FlowNode] = {}
    links: list[FlowLink] = []
    for column, source, target, label, kind, value in steps:
        if value <= 0:
            continue
        nodes.setdefault(source, FlowNode(id=source, label="Applied", column=0, kind="stage"))
        nodes[target] = FlowNode(id=target, label=label, column=column, kind=kind)
        links.append(FlowLink(source=source, target=target, value=value))
    order: dict[FlowKind, int] = {"stage": 0, "accepted": 1, "pending": 2, "rejected": 3, "drop": 4}
    return Flow(nodes=sorted(nodes.values(), key=lambda n: (n.column, order[n.kind])), links=links)


def dashboard_stats(
    session: Session, *, jobs_inbox: int, now: datetime, threshold: float, location_threshold: float
) -> DashboardStats:
    outcomes = application_outcomes(session)
    stages = current_stage_counts(session)
    return DashboardStats(
        flow=build_flow(outcomes, interview_outcomes(session)),
        jobs_inbox=jobs_inbox,
        active=outcomes.total - sum(stages.get(key, 0) for key in FINAL_STATUSES),
        to_apply=stages.get(INITIAL_ONLY_STATUS, 0),
        awaiting_reply=stages.get(APPLIED_STATUS, 0),
        interviews=stages.get(INTERVIEW_STATUS, 0),
        offers=stages.get(OFFER_STATUS, 0),
        responded=outcomes.responded,
        applied=outcomes.applied,
        daily_jobs=daily_jobs(session, now, threshold=threshold, location_threshold=location_threshold),
        upcoming=upcoming_rounds(session, now),
    )
