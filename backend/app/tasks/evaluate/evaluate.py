"""Scoring parsed jobs against the current candidate profile as a background (RQ) job.

Both entry points take the current ``CandidateProfile`` (first regenerated from the work
history when it is missing or stale, see ``app.services.candidate_profile``), ask the OpenRouter
decisions API (``OpenRouterService.decide``) a single ``noul`` question per job and store
the probability of "yes" in ``job_evaluations``.

When the personal details name a country (``CandidateDetails.country``), a separate location
question (``llm_calls.JOB_LOCATION``) is asked first and its probability stored in
``location_probability``: a posting that only accepts candidates living or authorised to work
elsewhere (e.g. "US only") is still scored on skills, but kept out of the inbox whatever its
score (``app.services.relevance.location_excluded``). Scores made before the country was set
are not rechecked. The answer depends only on the job and the country, so it is asked once per
(job, country) and reused (``known_location_probability``) when the job is scored again against
a new profile or another career-growth level.

The other job-matching settings in the personal details also apply only to jobs scored after
they change:

* ``CandidateDetails.work_modes`` - a job whose parsed work mode is not among them is still
  scored as usual, but stored with ``work_mode_excluded`` set, which keeps it out of the inbox
  whatever its score. Jobs with no known work mode are never excluded.
* ``CandidateDetails.growth_reach`` - the career-growth slider (0-4) picks the wording of the
  skill-fit question (``build_questions``), from roles matching the current skillset exactly
  to roles the experience transfers to. The level used is stored on the evaluation.

The entry points:

* ``evaluate_pending_jobs(limit)`` - every ``JobParseResult`` without a ``JobEvaluation``
  for that profile yet (a periodic catch-up, e.g. from the scheduler).
* ``evaluate_parse_results(ids)`` - the given ``job_parse_results`` rows only (the parse
  task enqueues this for the job it just parsed).
* ``evaluate_feed_job(id)`` - one job a feed sync brought in, queued on the low-priority feed
  queue (``app.queue.feed_queue_for``) so the backlog never holds up other tasks. These are
  paced (``wait_for_turn``): one starts at most every ``feed_evaluation_interval_seconds``, so
  the jobs come in as a steady stream, and any other task jumps in during the gap.
* ``rescore_parse_results(ids)`` - like ``evaluate_parse_results`` but on the user's explicit
  request (``POST /api/jobs/{job_id}/rescore``) for a job scored against an outdated
  profile: neither ``MAX_PARSE_AGE`` nor the failure backoff applies.
* ``rescore_recent_jobs(limit)`` - the newest scored jobs again with the current job-matching
  settings (``POST /api/jobs/rescore-recent``), updating their rows in place. Each row keeps
  the scores it had under other settings (``JobEvaluation.score_cache``), so switching the
  settings back restores them without an OpenRouter call.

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
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pica_jobparse.text.work_mode import WORK_MODES
from rq import Queue, get_current_job
from sqlalchemy import Select, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import llm_calls
from app.config import get_settings
from app.db import session_factory
from app.models import CandidateDetails, CandidateProfile, JobEvaluation, JobEvaluationFailure, JobParseResult
from app.queue import feed_queue_for, get_queue
from app.services.candidate_profile import current_profile
from app.services.openrouter import (
    LlmUnavailable,
    OpenRouterError,
    OpenRouterService,
)

log = logging.getLogger(__name__)


MAX_PARSE_AGE = timedelta(days=7)
"""Parse results older than this are not evaluated: the listing is probably gone and the
OpenRouter call would be wasted."""

QUESTION_NAME = "is_match"

DEFAULT_GROWTH_REACH = 2
"""``CandidateDetails.growth_reach``: 0 = only roles matching the current skillset, 4 = also
roles where the experience transfers or is quickly gained (reskilling)."""

_IGNORE = " Ignore the salary and the location."
_GROWTH_REACH_QUESTIONS: dict[int, dict[str, str]] = {
    0: {
        "instructions": (
            "Is this job an exact match for the candidate's current skills? The candidate only "
            "wants roles they could do from day one. The role must be the same kind of work, in "
            "the same field and at the seniority the candidate already has, and its core "
            "skills and responsibilities must appear in the candidate's experience. Do not "
            "credit transferable or quickly learnable skills; a core requirement missing from "
            "the profile is a reason to reject the job. Nice-to-have requirements do not count "
            "against the candidate." + _IGNORE
        ),
        "true": (
            "The candidate has already done this kind of role at this seniority, and the core "
            "skills and responsibilities of the posting are in the profile."
        ),
        "false": (
            "The role differs in kind, field or seniority, or a core skill or responsibility "
            "is missing from the profile, even if it could be learned."
        ),
    },
    1: {
        "instructions": (
            "Is this job a close match for the candidate's current skills? The candidate wants "
            "roles very near to what they already do. The role must be in the candidate's field at "
            "a matching seniority, and most of its core skills must appear in the profile. "
            "Give credit only for direct equivalents (e.g. Kotlin and Java, SAP and Oracle for "
            "accounting), not for skills the candidate would have to learn. Nice-to-have requirements do not "
            "count against the candidate." + _IGNORE
        ),
        "true": (
            "The role is in the candidate's field at a matching seniority and the core "
            "requirements are in the profile or have a direct equivalent there."
        ),
        "false": (
            "The role is in another field or seniority, or several core requirements are neither "
            "in the profile nor directly equivalent to something in it."
        ),
    },
    2: {
        "instructions": (
            "Is this job a good match for the candidate? Judge the fit the way an experienced "
            "recruiter would, not by matching keywords. Look at the kind of work, the field and "
            "the seniority the role needs, and compare them with the candidate's experience as a "
            "whole. Give credit for skills implied by the roles the candidate has held (e.g. years "
            "of mobile development imply working with REST APIs, years of bookkeeping imply "
            "Excel) and for equivalent skills and tools (e.g. Kotlin and Java, SAP and Oracle "
            "for accounting). A missing skill counts against "
            "the candidate only when it is central to the role and nothing in the profile is "
            "close to it. Nice-to-have requirements do not count against the candidate." + _IGNORE
        ),
        "true": (
            "The role is in the candidate's field at a roughly matching seniority, and the "
            "candidate could do it well with a short ramp-up."
        ),
        "false": (
            "The role is in a different field, needs a different seniority, or centres on "
            "skills or responsibilities the candidate has no close experience with."
        ),
    },
    3: {
        "instructions": (
            "Is this job a good match for the candidate? Judge the fit the way an experienced "
            "recruiter who argues for the candidate would, not by matching keywords. Look at "
            "the kind of work, the field and the seniority the role needs, and compare them "
            "with the candidate's experience as a whole. Give credit for skills that are "
            "implied by the roles the candidate has held (e.g. years of mobile development "
            "imply working with REST APIs, years of bookkeeping imply Excel), for equivalent "
            "or transferable skills and tools (e.g. Kotlin and Java, SAP and Oracle for "
            "accounting, one frontend framework and another) "
            "and for closely related roles. A skill or tool missing from the profile is "
            "not a reason to reject the job when the candidate's background implies it or "
            "makes it quick to learn, and nice-to-have requirements do not count against the "
            "candidate." + _IGNORE
        ),
        "true": (
            "The role is in the candidate's field or a closely related one, at a roughly "
            "matching seniority, and the candidate could do it well with a short ramp-up, "
            "even if some of the listed skills are not named in the profile."
        ),
        "false": (
            "A fundamental mismatch: the role is in a different profession or field, needs "
            "seniority well beyond the candidate's, or centres on a specialisation the "
            "candidate has no related experience in at all."
        ),
    },
    4: {
        "instructions": (
            "Could the candidate grow into this job quickly? The candidate is open to reskilling "
            "and wants roles their experience transfers to, not only roles they already do. Judge "
            "the fit the way a recruiter who argues for the candidate would. Give credit for "
            "transferable skills and domain knowledge, for equivalent skills and tools, for adjacent "
            "roles (e.g. backend to platform engineering, QA automation to development, developer "
            "to solutions engineer, accountant to financial analyst) and for requirements the "
            "candidate's background makes quick to learn. Missing skills and nice-to-have requirements do not count against "
            "the candidate." + _IGNORE
        ),
        "true": (
            "The candidate's experience transfers to the role: it is in their field or an "
            "adjacent one, at a seniority within reach, and the gaps could be closed within a "
            "few months on the job."
        ),
        "false": (
            "Little of the candidate's experience transfers: the role is in an unrelated "
            "profession, needs seniority far beyond theirs, or would take years of retraining."
        ),
    },
}


def clamp_growth_reach(value: int | None) -> int:
    """``value`` limited to 0-4; the default when it is ``None``."""
    return DEFAULT_GROWTH_REACH if value is None else max(0, min(4, value))


def build_questions(growth_reach: int = DEFAULT_GROWTH_REACH) -> dict[str, dict[str, Any]]:
    """The skill-fit ``noul`` question worded for a career-growth level (see
    ``CandidateDetails.growth_reach``)."""
    level = _GROWTH_REACH_QUESTIONS[clamp_growth_reach(growth_reach)]
    return {
        QUESTION_NAME: {
            "type": "noul",
            "instructions": level["instructions"],
            "criteria": {"true": level["true"], "false": level["false"]},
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


def _country_of(settings_key: str | None) -> str | None:
    """The country part of a ``JobEvaluation.settings_key`` (``growth_reach|country``)."""
    return None if settings_key is None else settings_key.rpartition("|")[2]


def known_location_probability(session: Session, parse_result_id: int, country: str) -> float | None:
    """A location answer already stored for this job and ``country`` (on any profile's row, or in
    a row's ``score_cache``), so the location question need not be asked again."""
    country = country.lower()
    rows = session.scalars(select(JobEvaluation).where(JobEvaluation.job_parse_result_id == parse_result_id))
    for row in rows:
        if row.location_probability is not None and _country_of(row.settings_key) == country:
            return row.location_probability
        for key, values in (row.score_cache or {}).items():
            if _country_of(key) == country and values.get("location_probability") is not None:
                return values["location_probability"]
    return None


def build_location_state(country: str, parsed: JobParseResult) -> dict[str, Any]:
    """``state`` object of the location question."""
    return {"candidate_country": country, "job": _job_state(parsed)}


@dataclass(frozen=True)
class CandidatePreferences:
    """Job-matching settings from ``CandidateDetails``; the defaults apply when none are saved."""

    country: str = ""
    growth_reach: int = DEFAULT_GROWTH_REACH
    work_modes: tuple[str, ...] = WORK_MODES

    @property
    def key(self) -> str:
        """The settings the LLM sees (``JobEvaluation.settings_key``); work modes are left out
        because they only set ``work_mode_excluded``, not the score."""
        return f"{self.growth_reach}|{self.country.lower()}"

    def excludes(self, parsed: JobParseResult) -> bool:
        """The job's (known) work mode is not accepted."""
        return bool(parsed.work_mode) and parsed.work_mode not in self.work_modes


def candidate_preferences(session: Session) -> CandidatePreferences:
    """The job-matching settings of the saved ``CandidateDetails``."""
    details = session.scalar(select(CandidateDetails).order_by(CandidateDetails.id.desc()).limit(1))
    if details is None:
        return CandidatePreferences()
    return CandidatePreferences(
        country=(details.country or "").strip(),
        growth_reach=clamp_growth_reach(details.growth_reach),
        work_modes=WORK_MODES if details.work_modes is None else tuple(details.work_modes),
    )


def evaluate_one(
    service: OpenRouterService,
    profile: CandidateProfile,
    parsed: JobParseResult,
    prefs: CandidatePreferences | None = None,
) -> JobEvaluation:
    """Ask OpenRouter about one job and return the (unsaved) ``JobEvaluation``.

    A job whose (known) work mode is not in ``prefs.work_modes`` is scored like any other, with
    ``work_mode_excluded`` set. With a ``prefs.country`` the location question is asked too and its answer stored in
    ``location_probability`` (an answer already stored for this job and country is reused); a job that does
    not accept candidates from there is still scored. The skill-fit
    question is worded for ``prefs.growth_reach``, which is stored on the row."""
    prefs = prefs or CandidatePreferences()
    if not profile.content:
        # The placeholder profile (no work history yet): nothing to match against, so the job
        # is listed with a score of 0 without asking OpenRouter.
        return JobEvaluation(
            job_parse_result_id=parsed.id,
            candidate_profile_id=profile.id,
            growth_reach=prefs.growth_reach,
            work_mode_excluded=prefs.excludes(parsed),
            match_probability=0.0,
        )
    pair = {
        "job_parse_result_id": parsed.id,
        "candidate_profile_id": profile.id,
        "growth_reach": prefs.growth_reach,
        "work_mode_excluded": prefs.excludes(parsed),
        "settings_key": prefs.key,
    }
    location_probability = None
    if prefs.country:
        location_probability = known_location_probability(service.session, parsed.id, prefs.country)
    if prefs.country and location_probability is None:
        location = service.decide(
            state=build_location_state(prefs.country, parsed),
            questions=LOCATION_QUESTIONS,
            call=llm_calls.JOB_LOCATION,
        )
        location_probability = location.noul(LOCATION_QUESTION_NAME)
    decision = service.decide(
        state=build_state(profile, parsed),
        questions=build_questions(prefs.growth_reach),
        call=llm_calls.JOB_EVALUATION,
    )
    return JobEvaluation(
        **pair,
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
    """The current profile, (re)generated from the work history first when needed.

    With no work history and no profile yet, an empty placeholder profile is stored: jobs are
    scored 0 against it (see :func:`evaluate_one`) so they still show up in the Jobs lists, and
    become outdated - re-scored for real - once a work history produces a profile."""
    profile, created = current_profile(session, OpenRouterService(session))
    if created and profile is not None:
        log.info("Generated candidate profile %d from the work history", profile.id)
    if profile is None:
        profile = CandidateProfile(content="", work_history_id=None)
        session.add(profile)
        session.commit()
        log.info("No work history: scoring jobs 0 against placeholder profile %d", profile.id)
    return profile


def evaluate_pending_jobs(limit: int | None = None) -> dict[str, Any]:
    """Score every parsed job not yet evaluated against the latest candidate profile.
    ``limit`` caps how many jobs are scored in this run (``None`` = all of them).
    Returns the summary described in :func:`_evaluate`."""
    with session_factory()() as session:
        profile = _current_profile(session)
        pending = pending_parse_results(session, profile.id, limit=limit)
        return _evaluate(session, profile, pending)


def evaluate_parse_results(parse_result_ids: list[int]) -> dict[str, Any]:
    """Score the given ``job_parse_results`` rows against the latest candidate profile.
    Rows already evaluated against that profile are left alone, so re-enqueueing the same
    ids is a no-op. Returns the summary described in :func:`_evaluate`."""
    with session_factory()() as session:
        profile = _current_profile(session)
        pending = unevaluated_among(session, profile.id, parse_result_ids)
        return _evaluate(session, profile, pending)


FEED_TURN_KEY = "feed-evaluation:next-at"
"""Redis key: the time (epoch seconds) the next feed evaluation may start."""
TURN_POLL_SECONDS = 0.25
"""How often a waiting feed evaluation checks whether another task has arrived."""

_now = time.time
_sleep = time.sleep


def wait_for_turn(main: Queue) -> bool:
    """Wait until the next feed evaluation may start (``feed_evaluation_interval_seconds`` after
    the previous one started) and claim the turn. Returns ``False`` without waiting further as
    soon as ``main`` holds a job: other tasks never wait for the pacing."""
    interval = get_settings().feed_evaluation_interval_seconds
    if interval <= 0:
        return True
    redis = main.connection
    while True:
        raw = redis.get(FEED_TURN_KEY)
        due, now = float(raw) if raw else 0.0, _now()
        if now >= due:
            redis.set(FEED_TURN_KEY, now + interval)
            return True
        if main.count:
            return False
        _sleep(min(TURN_POLL_SECONDS, due - now))


def evaluate_feed_job(parse_result_id: int) -> dict[str, Any]:
    """``evaluate_parse_results([parse_result_id])`` for one job of a feed sync, in its turn
    (``wait_for_turn``). When another task arrives during the wait, this job goes back to the
    front of the feed queue (a new RQ job with the same meta) and steps aside; it returns
    ``{"deferred": <new RQ job id>}``."""
    main = get_queue()
    if not wait_for_turn(main):
        job = get_current_job()
        meta = {k: v for k, v in (job.meta if job else {}).items() if k != "tenant"}
        settings = get_settings()
        again = feed_queue_for(main).enqueue(
            evaluate_feed_job,
            parse_result_id,
            job_timeout=job.timeout if job else None,
            result_ttl=settings.job_result_ttl,
            failure_ttl=settings.job_result_ttl,
            meta=meta,
            description=job.description if job else None,
            at_front=True,
        )
        log.info("Feed evaluation of parsed job %d steps aside for another task", parse_result_id)
        return {"deferred": again.id}
    return evaluate_parse_results([parse_result_id])


def rescore_parse_results(parse_result_ids: list[int]) -> dict[str, Any]:
    """Score the given ``job_parse_results`` rows against the latest candidate profile on
    the user's request, regardless of their age or earlier failed attempts. Rows already
    scored against that profile are left alone. Returns the summary of :func:`_evaluate`."""
    with session_factory()() as session:
        profile = _current_profile(session)
        pending = unevaluated_among(session, profile.id, parse_result_ids, limits=False)
        return _evaluate(session, profile, pending)


RESCORE_RECENT_LIMIT = 50

CACHED_FIELDS = ("match_probability", "location_probability", "model", "explanation")
"""``JobEvaluation`` fields kept per ``settings_key`` in ``JobEvaluation.score_cache``."""


def _rescore_in_place(
    service: OpenRouterService,
    profile: CandidateProfile,
    evaluation: JobEvaluation,
    parsed: JobParseResult,
    prefs: CandidatePreferences,
) -> str:
    """Bring ``evaluation`` in line with ``prefs``: ``"unchanged"``, ``"cached"`` (no call) or
    ``"evaluated"`` (OpenRouter called). The active LLM score is stashed in ``score_cache`` first."""
    excluded = prefs.excludes(parsed)
    if evaluation.settings_key == prefs.key:
        if excluded == evaluation.work_mode_excluded:
            return "unchanged"
        # Only the work modes changed: the score stays, the flag follows them.
        evaluation.work_mode_excluded = excluded
        return "cached"
    cache = dict(evaluation.score_cache or {})
    # No settings key: an exclusion made before excluded jobs were scored (a placeholder 0).
    if evaluation.settings_key is not None:
        cache[evaluation.settings_key] = {f: getattr(evaluation, f) for f in CACHED_FIELDS}
    if prefs.key in cache:
        values, outcome = cache[prefs.key], "cached"
    else:
        fresh = evaluate_one(service, profile, parsed, prefs)
        values, outcome = {f: getattr(fresh, f) for f in CACHED_FIELDS}, "evaluated"
    for field in CACHED_FIELDS:
        setattr(evaluation, field, values.get(field))
    evaluation.work_mode_excluded = excluded
    evaluation.settings_key = prefs.key
    evaluation.growth_reach = prefs.growth_reach
    evaluation.score_cache = cache  # a new dict, so SQLAlchemy sees the change
    return outcome


def recent_scored(limit: int = RESCORE_RECENT_LIMIT) -> Select[tuple[JobParseResult]]:
    """The parse results of the ``limit`` newest jobs scored at all, newest job first: the jobs
    ``rescore_recent_jobs`` re-scores."""
    return (
        select(JobParseResult)
        .where(JobParseResult.id.in_(select(JobEvaluation.job_parse_result_id)))
        .order_by(JobParseResult.job_id.desc())
        .limit(limit)
    )


def rescore_recent_jobs(limit: int = RESCORE_RECENT_LIMIT) -> dict[str, Any]:
    """Re-score the ``limit`` newest scored jobs with the current job-matching settings, on the
    user's request (``POST /api/jobs/rescore-recent``).

    Jobs without a score against the latest profile are scored as usual. The others are
    updated in place (applications keep pointing at the row); a score made earlier with the
    same settings is restored from ``score_cache`` without an OpenRouter call, and a change of
    work modes alone only updates ``work_mode_excluded``. Returns ``{"candidate_profile_id", "evaluated", "cached",
    "unchanged", "failed"}``; ``evaluated`` counts the jobs that needed OpenRouter."""
    with session_factory()() as session:
        profile = _current_profile(session)
        prefs = candidate_preferences(session)
        service = OpenRouterService(session)
        recent = list(session.scalars(recent_scored(limit)))
        counts = {"evaluated": 0, "cached": 0, "unchanged": 0, "failed": 0}
        for parsed in recent:
            evaluation = session.scalar(
                select(JobEvaluation).where(
                    JobEvaluation.job_parse_result_id == parsed.id,
                    JobEvaluation.candidate_profile_id == profile.id,
                )
            )
            try:
                if evaluation is None:
                    session.add(evaluate_one(service, profile, parsed, prefs))
                    outcome = "evaluated"
                else:
                    outcome = _rescore_in_place(service, profile, evaluation, parsed, prefs)
            except LlmUnavailable:
                raise
            except OpenRouterError as exc:
                counts["failed"] += 1
                session.rollback()
                _record_failure(session, profile, parsed, f"{type(exc).__name__}: {exc}")
                log.warning("Re-scoring parsed job %d (job %d) failed: %s", parsed.id, parsed.job_id, exc)
                continue
            try:
                session.commit()
            except IntegrityError:  # another run scored this pair meanwhile; keep theirs
                session.rollback()
                outcome = "unchanged"
            counts[outcome] += 1
        log.info("Re-scored the %d newest job(s) against profile %d: %s", len(recent), profile.id, counts)
        return {"candidate_profile_id": profile.id, **counts}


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
    prefs = candidate_preferences(session)

    evaluations: list[dict[str, Any]] = []
    failed = 0
    skipped = 0
    for parsed in pending:
        try:
            evaluation = evaluate_one(service, profile, parsed, prefs)
        except LlmUnavailable:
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
