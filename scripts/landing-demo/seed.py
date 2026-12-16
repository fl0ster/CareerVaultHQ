"""Fill a demo database with ``demo_data``: an onboarded account, its career, a job search in
progress and the work journal of the current position. Run through ``demo.py seed``, which
points the app at the demo database and installs the fake LLM first.

The rows the app would make with an LLM (job scores, the candidate profile) are written
directly; the CVs and the journal summaries are made by the app's own code, answered by the
fake LLM, so they are exactly what the app would show."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import demo_data as demo
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import init_db, session_factory
from app.models import (
    Application,
    ApplicationEvent,
    CandidateDetails,
    CandidateProfile,
    FeedState,
    GeneratedCV,
    GmailMonitorSettings,
    GmailProcessedMail,
    Job,
    JobDecision,
    JobEvaluation,
    JobEvaluationFailure,
    JobParseResult,
    ScrapeRun,
    ScrapeSource,
    WorkHistoryEntry,
    WorkJournalEntry,
)
from app.queue import feed_queue_for, get_queue
from app.services.applications import (
    APPLIED_STATUS,
    INTERVIEW_STATUS,
    OFFER_STATUS,
    REJECTED_STATUS,
    ensure_statuses,
    plan_parsed_rounds,
    record_event,
    set_job_decision,
    status_by_key,
)
from app.services.auth import mark_onboarded, register
from app.services.candidate_profile import scoring_entries, work_history_id, work_history_payload
from app.services.companies import company_for
from app.services.job_categories import get_category_settings
from app.services.openrouter import OpenRouterService
from app.services.work_journal import refresh_journal, refresh_suggestions
from app.tasks.career_growth import assess
from app.tasks.cv.generate import generate_cv
from app.tasks.evaluate import evaluate_feed_job
from app.tasks.parse.parse import EVALUATE_TIMEOUT, evaluation_meta

TODAY = date.today()
NOW = datetime.now(UTC)


def days_ago(n: int, hour: int = 10) -> datetime:
    return datetime.combine(TODAY - timedelta(days=n), time(hour, 0), tzinfo=UTC)


def seed_account(session: Session) -> None:
    user = register(session, demo.USERNAME, demo.PASSWORD, multitenant=False)
    mark_onboarded(session, user.id)


def seed_career(session: Session) -> dict[str, WorkHistoryEntry]:
    details = {k: v for k, v in demo.DETAILS.items()}
    session.add(CandidateDetails(**details))
    positions = {}
    for p in demo.POSITIONS:
        entry = WorkHistoryEntry(
            kind=WorkHistoryEntry.KIND_JOB,
            date_start=p["start"],
            date_end=p["end"],
            employer=p["employer"],
            role=p["role"],
            location=p["location"],
            tech=p["tech"],
            context=p["context"],
            transition=p["transition"],
        )
        session.add(entry)
        positions[p["key"]] = entry
    for e in demo.EDUCATION:
        session.add(
            WorkHistoryEntry(
                kind=WorkHistoryEntry.KIND_EDUCATION,
                date_start=e["start"],
                date_end=e["end"],
                employer=e["institution"],
                role=e["degree"],
                context=e["note"],
                tech=[],
            )
        )
    for c in demo.CERTIFICATES:
        session.add(
            WorkHistoryEntry(
                kind=WorkHistoryEntry.KIND_CERTIFICATE,
                date_start=c["start"],
                employer=c["issuer"],
                role=c["name"],
                tech=[],
            )
        )
    session.flush()
    company_for(session, "Fjord Systems")
    company_for(session, "Lumen Labs")
    company_for(session, "Pixelforge Studio")
    session.commit()
    return positions


def seed_profile(session: Session) -> CandidateProfile:
    """The candidate profile the jobs were scored against, built from the current history."""
    profile = CandidateProfile(
        content=demo.CANDIDATE_PROFILE,
        work_history_id=work_history_id(work_history_payload(scoring_entries(session))),
    )
    session.add(profile)
    categories = get_category_settings(session)
    categories.selected = ["engineering", "infrastructure"]
    categories.scores = demo.CATEGORY_FIT
    categories.scores_key = profile.work_history_id
    session.commit()
    return profile


def seed_jobs(session: Session, profile: CandidateProfile) -> dict[str, JobEvaluation]:
    sources = {}
    for key, name in demo.SOURCES:
        sources[key] = ScrapeSource(
            key=name,
            name=name,
            url=f"https://{name}/",
            health="healthy",
            last_run_at=days_ago(0, 7),
            last_success_at=days_ago(0, 7),
        )
        session.add(sources[key])
    run = ScrapeRun(status="finished", started_at=days_ago(0, 7), finished_at=days_ago(0, 7))
    session.add(run)
    session.add(
        FeedState(stream=FeedState.ORIGIN, value=get_settings().scraper_url, last_sync_at=NOW - timedelta(minutes=12))
    )
    session.flush()

    def parsed_job(j: dict, arrived: datetime) -> JobParseResult:
        company = company_for(session, j["company"])
        if j["tag"]:
            company.tag = j["tag"]
        source = sources[j["source"]]
        job = Job(
            link=f"https://{source.name}/offers/{j['key']}-{j['title'].lower().replace(' ', '-')}",
            source=source,
            scrape_run=run,
        )
        parsed = JobParseResult(
            job=job,
            title=j["title"],
            company=company,
            description=j["description"],
            interview_steps=[
                {"number": i, "title": title, "duration_minutes": mins} for i, (title, mins) in enumerate(j["steps"], 1)
            ],
            technologies=[{"name": t, "key": t.lower()} for t in j["tech"]],
            salary=j["salary"],
            work_mode=j["mode"],
            parsed_at=arrived,
        )
        session.add_all([job, parsed])
        return parsed

    evaluations = {}
    # Oldest first, so job ids follow the order the listings arrived in.
    for j in sorted(demo.JOBS, key=lambda j: -j["days_ago"]):
        evaluation = JobEvaluation(
            job_parse_result=parsed_job(j, days_ago(j["days_ago"], 8)),
            candidate_profile=profile,
            match_probability=j["p"],
            location_probability=0.97,
            growth_reach=demo.DETAILS["growth_reach"],
            work_mode_excluded=j["mode"] not in demo.DETAILS["work_modes"],
            settings_key=None,
            model="landing-demo",
            explanation=j["explanation"],
            created_at=days_ago(j["days_ago"], 9),
        )
        session.add(evaluation)
        evaluations[j["key"]] = evaluation
    # Parsed, not scored: the jobs clip queues them for scoring (``reset_incoming``, ``enqueue_incoming``).
    for j in demo.INCOMING_JOBS:
        parsed_job(j, NOW)
    session.commit()
    return evaluations


def make_cv(session: Session, parsed: JobParseResult) -> GeneratedCV:
    """Generate a CV for ``parsed`` with the app's own pipeline (and the fake LLM)."""
    cv = GeneratedCV(job_parse_result_id=parsed.id, rq_job_id=f"landing-demo-{parsed.id}")
    session.add(cv)
    session.commit()
    generate_cv(cv.id)
    session.expire_all()
    return session.get(GeneratedCV, cv.id)


def seed_applications(session: Session, evaluations: dict[str, JobEvaluation]) -> None:
    ensure_statuses(session)
    session.commit()
    for j in demo.JOBS:
        state = j["application"]
        if state is None:
            continue
        evaluation = evaluations[j["key"]]
        parsed = evaluation.job_parse_result
        application = Application(
            job_parse_result_id=parsed.id,
            job_evaluation_id=evaluation.id,
            created_at=days_ago(j["days_ago"] - 1),
        )
        applied = j["days_ago"] - 1
        application.events.append(
            ApplicationEvent(status=status_by_key(session, APPLIED_STATUS), occurred_at=days_ago(applied, 11))
        )
        plan_parsed_rounds(session, application, parsed)
        session.add(application)
        set_job_decision(session, parsed.id, "accepted")
        session.flush()

        if state in ("interview", "offer"):
            # Into the interview stage, then the rounds held so far.
            record_event(session, application, INTERVIEW_STATUS, occurred_at=days_ago(applied - 3, 9))
            held = j.get("held", 1) if state == "interview" else len(j["steps"])
            for n in range(held):
                record_event(
                    session,
                    application,
                    INTERVIEW_STATUS,
                    occurred_at=days_ago(applied - 4 - 3 * n, 14),
                    note="Went well." if n == 0 else "",
                )
        if state == "offer":
            record_event(
                session,
                application,
                OFFER_STATUS,
                occurred_at=days_ago(2, 16),
                note="Offer by phone, written terms to follow.",
            )
            application.salary_override = {
                "min": 34000.0,
                "max": 34000.0,
                "currency": "PLN",
                "period": "month",
                "gross": True,
            }
        if state == "rejected":
            record_event(
                session,
                application,
                REJECTED_STATUS,
                occurred_at=days_ago(4, 8),
                source=ApplicationEvent.SOURCE_GMAIL,
                source_ref="demo-mail-orbital",
                note="Unfortunately, we have decided to move forward with other candidates.",
            )
            session.add(
                GmailProcessedMail(
                    message_id="demo-mail-orbital",
                    subject=f"Your application: {j['title']}",
                    sender="careers@orbital-freight.example",
                    received_at=days_ago(4, 8),
                    outcome=GmailProcessedMail.OUTCOME_APPLIED,
                    probability=0.97,
                    company=j["company"],
                    role=j["title"],
                    application_id=application.id,
                )
            )
        session.commit()

        cv = make_cv(session, parsed)
        application.generated_cv_id = cv.id
        session.commit()


def assess_offers(session: Session) -> None:
    """The career-growth assessment the worker makes when an application reaches an offer, made
    here with the app's own task (and the fake LLM), so the Offers page has one to compare. Last,
    as it is tied to the work history as it stands (the journal rewrites a description)."""
    for application in session.scalars(select(Application)).all():
        if application.current_event is None or application.current_event.status.key != OFFER_STATUS:
            continue
        rq_job_id = f"landing-demo-growth-{application.id}"
        application.career_growth = {"status": "queued", "rq_job_id": rq_job_id}
        session.commit()
        assess(session, application, OpenRouterService(session), rq_job_id)


def seed_gmail(session: Session) -> None:
    session.add(
        GmailMonitorSettings(
            enabled=True,
            script_url="https://script.google.com/macros/s/landing-demo/exec",
            secret="landing-demo",
            last_run_at=days_ago(0, 9),
            last_status="ok",
            # The shape app.tasks.gmail.rejections.RunSummary.as_dict() stores.
            last_summary={
                "fetched": 14,
                "skipped": 9,
                "failed": 0,
                "outcomes": {"applied": 1, "not_rejection": 4},
                "applied": [],
                "interview_steps": {"skipped": 0, "failed": 0, "outcomes": {"applied": 1, "no_steps": 3}, "applied": []},
            },
            # Never reached: the demo runs no scheduler (and the script URL goes nowhere).
            next_run_at=NOW + timedelta(minutes=21),
        )
    )
    session.commit()


def seed_journal(session: Session, current: WorkHistoryEntry) -> None:
    for days, body in demo.JOURNAL:
        logged = TODAY - timedelta(days=days)
        session.add(
            WorkJournalEntry(
                work_history_id=current.id,
                logged_on=logged,
                body=body,
                created_at=datetime.combine(logged, time(17, 30), tzinfo=UTC),
            )
        )
    session.commit()
    session.refresh(current)
    service = OpenRouterService(session)
    warnings = refresh_journal(session, current, service) + refresh_suggestions(session, current, service)
    if warnings:
        print("journal warnings:", warnings)


def run(*, empty: bool = False) -> None:
    init_db()
    if empty:
        print(f"Empty demo database at {get_settings().database_url}")
        return
    with session_factory()() as session:
        seed_account(session)
        positions = seed_career(session)
        profile = seed_profile(session)
        evaluations = seed_jobs(session, profile)
        seed_applications(session, evaluations)
        seed_gmail(session)
        seed_journal(session, positions["fjord-senior"])
        assess_offers(session)
    print(f"Seeded {get_settings().database_url}; sign in as {demo.USERNAME} / {demo.PASSWORD}")


def _incoming(session: Session) -> list[JobParseResult]:
    """The parsed rows of ``demo.INCOMING_JOBS``, in their order."""
    by_title = {r.title: r for r in session.scalars(select(JobParseResult))}
    return [by_title[j["title"]] for j in demo.INCOMING_JOBS]


def reset_incoming() -> None:
    """Undo what the jobs clip did with the incoming jobs (their scores, the decisions on them,
    an application made for one and its CV), so the clip can be recorded again (in the other
    theme) without seeding again."""
    with session_factory()() as session:
        ids = [r.id for r in _incoming(session)]
        for model in (Application, JobDecision, GeneratedCV, JobEvaluation, JobEvaluationFailure):
            for row in session.scalars(select(model).where(model.job_parse_result_id.in_(ids))):
                session.delete(row)
        session.commit()


def enqueue_incoming() -> None:
    """Queue the incoming jobs for scoring the way a feed sync does (``enqueue_feed_evaluation``),
    except at the back of the feed queue, so they are scored in their order whenever the worker
    takes the first."""
    settings = get_settings()
    queue = feed_queue_for(get_queue())
    with session_factory()() as session:
        for parsed in _incoming(session):
            meta, description = evaluation_meta(parsed)
            queue.enqueue(
                evaluate_feed_job,
                parsed.id,
                job_timeout=EVALUATE_TIMEOUT,
                result_ttl=settings.job_result_ttl,
                meta=meta,
                description=description,
            )
