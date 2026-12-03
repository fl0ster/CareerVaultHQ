"""Scoring parsed jobs against the current candidate profile as a background (RQ) job.

Both entry points take the current ``CandidateProfile`` (first regenerated from the work
history when it is missing or stale, see ``app.services.candidate_profile``), ask the OpenRouter
decisions API (``OpenRouterService.decide``) a single ``noul`` question per job and store
the probability of "yes" in ``job_evaluations``.

When the personal details name a country (``CandidateDetails.country``), a separate location
question (``llm_calls.JOB_LOCATION``) is asked first: a posting that only accepts candidates
living or authorised to work elsewhere (e.g. "US only") is stored with a score of 0 and its
probability in ``location_probability``, without the skill-fit call. Scores made before the
country was set are not rechecked.

The entry points:

* ``evaluate_pending_jobs(limit)`` - every ``JobParseResult`` without a ``JobEvaluation``
  for that profile yet (a periodic catch-up, e.g. from the scheduler).
* ``evaluate_parse_results(ids)`` - the given ``job_parse_results`` rows only (the parse
  task enqueues this for the job it just parsed).
* ``rescore_parse_results(ids)`` - like ``evaluate_parse_results`` but on the user's explicit
  request (``POST /api/jobs/{job_id}/rescore``) for a job scored against an outdated
  profile: neither ``MAX_PARSE_AGE`` nor the failure backoff applies.

Jobs are scored one by one and each result is committed on its own, so a failure (or a
worker restart) half-way through loses nothing: re-running picks up where it stopped.

The task is idempotent per (parsed job, profile) pair: a pair that already has a row in
``job_evaluations`` is never selected again, and the table's unique constraint guarantees
that even two runs overlapping in time cannot store the pair twice (the loser's insert is
discarded and counted under ``skipped``).

A failed OpenRouter call is recorded in ``job_evaluation_failures`` and the pair is only
retried after an exponential backoff (``evaluate_retry_backoff_seconds``), at most
``evaluate_max_attempts`` times, so a broken job or provider is not hammered on every run.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import llm_calls
from app.config import get_settings
from app.db import init_db, session_factory
from app.models import CandidateDetails, CandidateProfile, JobEvaluation, JobEvaluationFailure, JobParseResult
from app.services.candidate_profile import current_profile
from app.services.openrouter import (
    OpenRouterError,
    OpenRouterNotConfigured,
    OpenRouterService,
)

log = logging.getLogger(__name__)


MAX_PARSE_AGE = timedelta(days=7)
"""Parse results older than this are not evaluated: the listing is probably gone and the
OpenRouter call would be wasted."""

QUESTION_NAME = "is_match"
QUESTIONS: dict[str, dict[str, Any]] = {
    QUESTION_NAME: {
        "type": "noul",
        "instructions": (
            "Is this job a good match for the candidate? Judge the fit the way an experienced "
            "recruiter who argues for the candidate would, not by matching keywords. Look at "
            "the kind of work, the field and the seniority the role needs, and compare them "
            "with the candidate's experience as a whole. Give credit for skills that are "
            "implied by the roles the candidate has held (e.g. years of mobile development "
            "imply working with REST APIs), for equivalent or transferable technologies "
            "(e.g. Kotlin and Java, PostgreSQL and MySQL, one frontend framework and another) "
            "and for closely related roles. A technology or tool missing from the profile is "
            "not a reason to reject the job when the candidate's background implies it or "
            "makes it quick to learn, and nice-to-have requirements do not count against the "
            "candidate. Ignore the salary and the location."
        ),
        "criteria": {
            "true": (
                "The role is in the candidate's field or a closely related one, at a roughly "
                "matching seniority, and the candidate could do it well with a short ramp-up, "
                "even if some of the listed technologies are not named in the profile."
            ),
            "false": (
                "A fundamental mismatch: the role is in a different profession or field, needs "
                "seniority well beyond the candidate's, or centres on a specialisation the "
                "candidate has no related experience in at all."
            ),
        },
    }
}


LOCATION_QUESTION_NAME = "accepts_location"
LOCATION_QUESTIONS: dict[str, dict[str, Any]] = {
    LOCATION_QUESTION_NAME: {
        "type": "noul",
        "instructions": (
            "Can a candidate who lives in candidate_country apply for this job? Answer no only "
            "when the job description explicitly limits where candidates must live, be based "
            "or be authorised to work (e.g. 'US only', 'must reside in the EU', 'must be "
            "authorised to work in the United States', 'open to candidates in LATAM') and "
            "candidate_country is outside that area. On-site or hybrid work in another country, "
            "relocation, wishes for time-zone overlap, or no statement about location at all "
            "are not restrictions."
        ),
        "criteria": {
            "true": (
                "The posting states no restriction on where candidates live or are authorised "
                "to work, or the candidate's country is within the allowed area."
            ),
            "false": (
                "The posting explicitly accepts only candidates living or authorised to work in "
                "countries or regions that do not include the candidate's country."
            ),
        },
    }
}


class NoCandidateProfile(RuntimeError):
    """``candidate_profiles`` is empty, so there is nothing to evaluate against."""


def _unevaluated_query(profile_id: int, *, now: datetime | None = None, limits: bool = True):
    """``JobParseResult`` rows without a ``JobEvaluation`` for ``profile_id``, oldest first.
    With ``limits`` only rows parsed within ``MAX_PARSE_AGE`` and not waiting out a failure
    backoff are selected."""
    now = now or datetime.now(UTC)
    evaluated = select(JobEvaluation.job_parse_result_id).where(JobEvaluation.candidate_profile_id == profile_id)
    stmt = select(JobParseResult).where(JobParseResult.id.not_in(evaluated)).order_by(JobParseResult.id)
    if not limits:
        return stmt
    backing_off = select(JobEvaluationFailure.job_parse_result_id).where(
        JobEvaluationFailure.candidate_profile_id == profile_id,
        or_(
            JobEvaluationFailure.attempts >= get_settings().evaluate_max_attempts,
            JobEvaluationFailure.next_attempt_at > now,
        ),
    )
    return stmt.where(JobParseResult.id.not_in(backing_off)).where(JobParseResult.parsed_at >= now - MAX_PARSE_AGE)


def pending_parse_results(session: Session, profile_id: int, *, limit: int | None = None) -> list[JobParseResult]:
    """Up to ``limit`` parsed jobs not yet evaluated against ``profile_id``."""
    stmt = _unevaluated_query(profile_id)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(session.scalars(stmt))


def unevaluated_among(
    session: Session, profile_id: int, parse_result_ids: list[int], *, limits: bool = True
) -> list[JobParseResult]:
    """Those of ``parse_result_ids`` not yet evaluated against ``profile_id`` (``limits``:
    see ``_unevaluated_query``)."""
    if not parse_result_ids:
        return []
    stmt = _unevaluated_query(profile_id, limits=limits).where(JobParseResult.id.in_(parse_result_ids))
    return list(session.scalars(stmt))


def _job_state(parsed: JobParseResult) -> dict[str, str]:
    return {
        "title": parsed.title or "",
        "company": parsed.company.name if parsed.company else "",
        "description": parsed.description or "",
    }


def build_state(profile: CandidateProfile, parsed: JobParseResult) -> dict[str, Any]:
    """``state`` object sent to the decisions API."""
    return {"candidate_profile": profile.content, "job": _job_state(parsed)}


def build_location_state(country: str, parsed: JobParseResult) -> dict[str, Any]:
    """``state`` object of the location question."""
    return {"candidate_country": country, "job": _job_state(parsed)}


def candidate_country(session: Session) -> str:
    """``CandidateDetails.country`` of the saved details; blank when none are saved."""
    country = session.scalar(select(CandidateDetails.country).order_by(CandidateDetails.id.desc()).limit(1))
    return (country or "").strip()


def evaluate_one(
    service: OpenRouterService, profile: CandidateProfile, parsed: JobParseResult, country: str = ""
) -> JobEvaluation:
    """Ask OpenRouter about one job and return the (unsaved) ``JobEvaluation``. With a
    ``country`` the location question is asked first; a job that does not accept candidates
    from there gets a score of 0 without the skill-fit call."""
    location_probability = None
    if country:
        location = service.decide(
            state=build_location_state(country, parsed), questions=LOCATION_QUESTIONS, call=llm_calls.JOB_LOCATION
        )
        location_probability = location.noul(LOCATION_QUESTION_NAME)
        if location_probability < get_settings().location_match_threshold:
            return JobEvaluation(
                job_parse_result_id=parsed.id,
                candidate_profile_id=profile.id,
                match_probability=0.0,
                location_probability=location_probability,
                model=location.model,
            )
    decision = service.decide(state=build_state(profile, parsed), questions=QUESTIONS, call=llm_calls.JOB_EVALUATION)
    return JobEvaluation(
        job_parse_result_id=parsed.id,
        candidate_profile_id=profile.id,
        match_probability=decision.noul(QUESTION_NAME),
        location_probability=location_probability,
        model=decision.model,
    )


def _record_failure(session: Session, profile: CandidateProfile, parsed: JobParseResult, error: str) -> None:
    """Bump the failure row for the pair and push its ``next_attempt_at`` out
    exponentially: ``backoff * 2**(attempts-1)``."""
    settings = get_settings()
    failure = session.scalar(
        select(JobEvaluationFailure).where(
            JobEvaluationFailure.job_parse_result_id == parsed.id,
            JobEvaluationFailure.candidate_profile_id == profile.id,
        )
    )
    if failure is None:
        failure = JobEvaluationFailure(job_parse_result_id=parsed.id, candidate_profile_id=profile.id, attempts=0)
        session.add(failure)
    failure.attempts += 1
    failure.last_error = error[:2000]
    failure.last_attempt_at = datetime.now(UTC)
    failure.next_attempt_at = failure.last_attempt_at + timedelta(
        seconds=settings.evaluate_retry_backoff_seconds * 2 ** (failure.attempts - 1)
    )
    try:
        session.commit()
    except IntegrityError:  # a concurrent run recorded the same failure; theirs is enough
        session.rollback()


def _clear_failure(session: Session, profile: CandidateProfile, parsed: JobParseResult) -> None:
    session.execute(
        delete(JobEvaluationFailure).where(
            JobEvaluationFailure.job_parse_result_id == parsed.id,
            JobEvaluationFailure.candidate_profile_id == profile.id,
        )
    )


def _current_profile(session: Session) -> CandidateProfile:
    """The current profile, (re)generated from the work history first when needed."""
    profile, created = current_profile(session, OpenRouterService(session))
    if created and profile is not None:
        log.info("Generated candidate profile %d from the work history", profile.id)
    if profile is None:
        raise NoCandidateProfile("no candidate profile to evaluate jobs against")
    return profile


def evaluate_pending_jobs(limit: int | None = None) -> dict[str, Any]:
    """Score every parsed job not yet evaluated against the latest candidate profile.
    ``limit`` caps how many jobs are scored in this run (``None`` = all of them).
    Returns the summary described in :func:`_evaluate`."""
    init_db()
    with session_factory()() as session:
        profile = _current_profile(session)
        pending = pending_parse_results(session, profile.id, limit=limit)
        return _evaluate(session, profile, pending)


def evaluate_parse_results(parse_result_ids: list[int]) -> dict[str, Any]:
    """Score the given ``job_parse_results`` rows against the latest candidate profile.
    Rows already evaluated against that profile are left alone, so re-enqueueing the same
    ids is a no-op. Returns the summary described in :func:`_evaluate`."""
    init_db()
    with session_factory()() as session:
        profile = _current_profile(session)
        pending = unevaluated_among(session, profile.id, parse_result_ids)
        return _evaluate(session, profile, pending)


def rescore_parse_results(parse_result_ids: list[int]) -> dict[str, Any]:
    """Score the given ``job_parse_results`` rows against the latest candidate profile on
    the user's request, regardless of their age or earlier failed attempts. Rows already
    scored against that profile are left alone. Returns the summary of :func:`_evaluate`."""
    init_db()
    with session_factory()() as session:
        profile = _current_profile(session)
        pending = unevaluated_among(session, profile.id, parse_result_ids, limits=False)
        return _evaluate(session, profile, pending)


def _evaluate(session: Session, profile: CandidateProfile, pending: list[JobParseResult]) -> dict[str, Any]:
    """Score ``pending`` one by one, committing each ``JobEvaluation`` on its own.

    Returns::

        {
            "candidate_profile_id": <id of the profile used>,
            "pending": <jobs that needed scoring when the run started>,
            "evaluated": <jobs scored and saved>,
            "failed": <jobs whose OpenRouter call failed>,
            "skipped": <jobs another run evaluated meanwhile (nothing stored)>,
            "evaluations": [
                {"job_parse_result_id": .., "job_id": .., "match_probability": ..}, ...
            ],
        }

    A failing OpenRouter call skips that job: the failure is recorded and the job is
    retried after a backoff (see ``_record_failure``). Only a missing API key aborts the
    whole run.
    """
    log.info("Evaluating %d parsed job(s) against candidate profile %d", len(pending), profile.id)
    service = OpenRouterService(session)
    country = candidate_country(session)

    evaluations: list[dict[str, Any]] = []
    failed = 0
    skipped = 0
    for parsed in pending:
        try:
            evaluation = evaluate_one(service, profile, parsed, country)
        except OpenRouterNotConfigured:
            raise  # OPENROUTER_API_KEY missing: nothing will succeed, bail out
        except OpenRouterError as exc:
            failed += 1
            session.rollback()
            _record_failure(session, profile, parsed, f"{type(exc).__name__}: {exc}")
            log.warning("Evaluating parsed job %d (job %d) failed: %s", parsed.id, parsed.job_id, exc)
            continue
        session.add(evaluation)
        try:
            _clear_failure(session, profile, parsed)
            session.commit()
        except IntegrityError:
            # Another run scored this pair since we selected it; keep theirs.
            session.rollback()
            skipped += 1
            log.info(
                "Parsed job %d already evaluated against profile %d, skipping",
                parsed.id,
                profile.id,
            )
            continue
        evaluations.append(
            {
                "job_parse_result_id": parsed.id,
                "job_id": parsed.job_id,
                "match_probability": evaluation.match_probability,
            }
        )
        log.info(
            "Job %d (%r at %r): match probability %.3f%s",
            parsed.job_id,
            parsed.title,
            parsed.company.name if parsed.company else None,
            evaluation.match_probability,
            "" if evaluation.location_probability is None else f", location {evaluation.location_probability:.3f}",
        )

    return {
        "candidate_profile_id": profile.id,
        "pending": len(pending),
        "evaluated": len(evaluations),
        "failed": failed,
        "skipped": skipped,
        "evaluations": evaluations,
    }
