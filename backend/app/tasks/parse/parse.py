"""Parsing a scraped job's raw HTML as a background (RQ) job.

The scrape task inserts a ``PendingJobParseRun`` row for every new ``Job`` and enqueues
``parse_job(pending_id)``. The task looks up the job's ``source.key`` module in
``app.tasks.scrape.sources`` and calls its ``parse_<field>(html, url)`` hook for every
field in ``FIELDS`` (currently ``title``, ``company`` and ``description``). ``title`` and
``description`` are stored verbatim in ``job_parse_results``; the raw ``company`` string is
never stored there but resolved through ``app.services.companies.resolve_company`` to a
canonical ``companies`` row whose id is written to ``job_parse_results.company_id``. The
source's optional ``parse_salary(html)`` hook (or, without one,
``careervault_jobparse.text.salary.salary_from_text`` over the description) fills
``job_parse_results.salary``; a salary parser failure only leaves it unset. Likewise the
optional ``parse_work_mode(html)`` hook (or ``careervault_jobparse.text.work_mode.work_mode_from_text``
over the description) fills ``job_parse_results.work_mode`` (remote / hybrid / office). The
pending row is then marked ``COMPLETED`` with the time the parse happened. Finally
``app.tasks.evaluate.evaluate_parse_results`` is enqueued at the front of the queue for the
parsed job, so it gets scored against the current candidate profile right after its parse
rather than after every other queued parse task.

The LLM extractions (``extract_interview_steps`` into ``job_parse_results.interview_steps``,
``extract_technologies`` into ``job_parse_results.technologies``; both live in the shared
``careervault_jobparse.enrich`` package and run here through the app's ``OpenRouterService``)
are not part of the parse: they only run once the job
is shortlisted, in ``app.tasks.parse.enrich.enrich_job``.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from types import ModuleType
from typing import Any

from careervault_jobparse.enrich.interview_steps import (  # noqa: F401 - re-exported
    FAITHFUL_QUESTION,
    INTERVIEW_STEPS_THRESHOLD,
    PRESENCE_QUESTION,
    InterviewStep,
    InterviewStepsResult,
)
from careervault_jobparse.enrich.interview_steps import extract_interview_steps as _extract_interview_steps
from careervault_jobparse.enrich.technologies import extract_technologies as _extract_technologies
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import WORK_MODES, work_mode_from_text
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import init_db, session_factory
from app.models import Job, JobParseResult, PendingJobParseRun
from app.queue import get_queue
from app.services.companies import CompanyMatch, resolve_company
from app.services.openrouter import OpenRouterLlm, OpenRouterNotConfigured, OpenRouterService
from app.tasks.evaluate import evaluate_parse_results
from app.tasks.scrape.sources import load_source

log = logging.getLogger(__name__)

EVALUATE_TIMEOUT = 300
"""RQ ``job_timeout`` for the evaluation enqueued after a parse (one OpenRouter call)."""


FIELDS = ("title", "company", "description")
"""Fields extracted by the source's ``parse_<field>(html, url)`` hook. All but ``company``
are columns of ``JobParseResult``; ``company`` is resolved to ``company_id``."""

TEXT_FIELDS = tuple(field for field in FIELDS if field != "company")
"""The fields of ``FIELDS`` stored verbatim on ``JobParseResult``."""


def extract_interview_steps(
    service: OpenRouterService,
    text: str | None,
    *,
    source: str | None = None,
    private: bool = False,
) -> InterviewStepsResult:
    """``careervault_jobparse.enrich.extract_interview_steps`` through the app's
    ``OpenRouterService`` (its models and ``openrouter_calls`` log)."""
    return _extract_interview_steps(OpenRouterLlm(service), text, source=source, private=private)


def extract_technologies(service: OpenRouterService, text: str | None) -> list[dict[str, str]]:
    """``careervault_jobparse.enrich.extract_technologies`` through the app's
    ``OpenRouterService``."""
    return _extract_technologies(OpenRouterLlm(service), text)


def store_technologies(session: Session, result: JobParseResult) -> list[dict[str, str]] | None:
    """Run ``extract_technologies`` on ``result.description`` and store them in
    ``result.technologies`` (not committed). Failures are logged and leave ``None``."""
    try:
        technologies = extract_technologies(OpenRouterService(session), result.description)
    except OpenRouterNotConfigured:
        log.info("OpenRouter not configured; technologies of job %d not extracted", result.job_id)
        result.technologies = None
        return None
    except Exception:
        log.exception("Extracting technologies of job %d failed", result.job_id)
        result.technologies = None
        return None
    result.technologies = technologies
    return technologies


def store_interview_steps(session: Session, result: JobParseResult) -> list[InterviewStep] | None:
    """Run ``extract_interview_steps`` on ``result.description`` and store the steps in
    ``result.interview_steps`` (not committed). An OpenRouter failure (or missing API key) is
    logged and leaves ``None``: the parse itself must not fail because of it."""
    try:
        steps = extract_interview_steps(OpenRouterService(session), result.description).steps
    except OpenRouterNotConfigured:
        log.info("OpenRouter not configured; interview steps of job %d not extracted", result.job_id)
        result.interview_steps = None
        return None
    except Exception:
        log.exception("Extracting interview steps of job %d failed", result.job_id)
        result.interview_steps = None
        return None
    result.interview_steps = [asdict(step) for step in steps]
    return steps


class JobParseError(RuntimeError):
    """The job cannot be parsed (no HTML, unknown source, source has no parser)."""


def _source_module(job: Job) -> ModuleType:
    try:
        return load_source(job.source.key)
    except ValueError as exc:
        raise JobParseError(str(exc)) from exc


def parse_field(job: Job, field: str, module: ModuleType | None = None) -> str:
    """Dispatch to ``app.tasks.scrape.sources.<job.source.key>.parse_<field>(html)``."""
    if not job.html:
        raise JobParseError(f"job {job.id} has no HTML to parse")
    module = module or _source_module(job)
    parser = getattr(module, f"parse_{field}", None)
    if parser is None:
        raise JobParseError(f"source {job.source.key!r} does not define parse_{field}")
    return parser(job.html)


def parse_title(job: Job) -> str:
    return parse_field(job, "title")


def parse_company(job: Job) -> str:
    return parse_field(job, "company")


def parse_description(job: Job) -> str:
    return parse_field(job, "description")


def parse_fields(job: Job) -> dict[str, str]:
    """``{field: value}`` for every field in ``FIELDS``."""
    module = _source_module(job)
    return {field: parse_field(job, field, module) for field in FIELDS}


def _parse_optional(job: Job, field: str, fallback: Callable[[], Any], module: ModuleType | None) -> Any:
    """The source's optional ``parse_<field>(html)`` hook when it defines one and it finds
    something, else ``fallback()``. Best effort: a failing parser is logged and yields
    ``None`` rather than failing the parse."""
    module = module or _source_module(job)
    parser = getattr(module, f"parse_{field}", None)
    try:
        if parser is not None and job.html:
            value = parser(job.html)
            if value:
                return value
        return fallback()
    except Exception:  # noqa: BLE001 - optional fields must not fail the parse
        log.exception("Parsing the %s of job %d failed", field, job.id)
        return None


def parse_salary(job: Job, description: str, module: ModuleType | None = None) -> dict | None:
    """Salary of ``job``: the source's ``parse_salary(html)`` hook when it defines one,
    else the first salary stated in ``description``."""
    return _parse_optional(job, "salary", lambda: salary_from_text(description), module)


def parse_work_mode(job: Job, description: str, module: ModuleType | None = None) -> str | None:
    """Work mode of ``job`` (one of ``WORK_MODES``): the source's ``parse_work_mode(html)``
    hook when it defines one, else the work mode stated in ``description``. A value outside
    ``WORK_MODES`` is logged and dropped."""
    mode = _parse_optional(job, "work_mode", lambda: work_mode_from_text(description), module)
    if mode is not None and mode not in WORK_MODES:
        log.warning("Source %r returned unknown work mode %r for job %d", job.source.key, mode, job.id)
        return None
    return mode


def _save_result(
    session: Session, job: Job, values: dict[str, str], salary: dict | None = None, work_mode: str | None = None
) -> tuple[JobParseResult, CompanyMatch | None]:
    """Upsert the ``JobParseResult`` of ``job``; the ``company`` value goes through the
    company ingestion pipeline and only the canonical ``company_id`` is stored."""
    result = session.scalar(select(JobParseResult).where(JobParseResult.job_id == job.id))
    if result is None:
        result = JobParseResult(job_id=job.id)
        session.add(result)
    for field in TEXT_FIELDS:
        setattr(result, field, values.get(field) or None)
    result.salary = salary or None
    result.work_mode = work_mode
    match = resolve_company(session, values.get("company", ""), source=job.source)
    result.company = match.company if match else None
    result.parsed_at = datetime.now(UTC)
    return result, match


def enqueue_evaluation(result: JobParseResult) -> str | None:
    """Enqueue ``evaluate_parse_results([result.id])`` (``result`` must be committed) and return the
    RQ job id. The job goes to the *front* of the queue, so the worker scores this job right
    after parsing it instead of behind every other parse task a scrape run has queued: a
    scraped job reaches the evaluations list as soon as possible. Failing to reach Redis is
    logged, not raised: the parse itself succeeded and a later ``evaluate_pending_jobs()``
    run picks the job up anyway."""
    settings = get_settings()
    try:
        rq_job = get_queue().enqueue(
            evaluate_parse_results,
            [result.id],
            job_id=uuid.uuid4().hex,
            job_timeout=EVALUATE_TIMEOUT,
            result_ttl=settings.job_result_ttl,
            failure_ttl=settings.job_result_ttl,
            meta={"job_parse_result_id": result.id, "job_id": result.job_id},
            description=f"evaluate job {result.job_id}",
            at_front=True,
        )
    except Exception:
        log.exception("Could not enqueue evaluation of job %d", result.job_id)
        return None
    return rq_job.id


def parse_job(pending_id: int) -> dict[str, Any]:
    """Parse the job referenced by ``pending_job_parse_runs.id == pending_id``.

    Returns::

        {
            "pending_id": <id of the PendingJobParseRun row>,
            "job_id": <id of the parsed Job>,
            "source": "<source module name>",
            "title": "<extracted title>",
            "company": "<canonical company name, or None>",
            "company_id": <id of the canonical companies row, or None>,
            "company_match": "<alias | exact | fuzzy | new, or None>",
            "description_chars": <length of the extracted description>,
            "salary": <parsed salary dict, or None (only on a fresh parse)>,
            "work_mode": "<remote | hybrid | office, or None (only on a fresh parse)>",
            "evaluate_job": "<RQ job id of the enqueued evaluation, or None>",
        }

    Raises on failure after marking the pending row ``FAILED`` so RQ records the job as
    failed and the error is visible in the database as well.
    """
    init_db()
    with session_factory()() as session:
        pending = session.get(PendingJobParseRun, pending_id)

        if pending is None:
            raise ValueError(f"unknown pending parse run: {pending_id}")

        job = session.get(Job, pending.job_id)
        if job is None:
            raise ValueError(f"pending parse run {pending_id} references a missing job")

        if pending.status == PendingJobParseRun.STATUS_COMPLETED:
            log.info("Job %d was already parsed", job.id)
            result = session.scalar(select(JobParseResult).where(JobParseResult.job_id == job.id))
            company = result.company if result else None
            return {
                "pending_id": pending.id,
                "job_id": job.id,
                "source": job.source.key,
                "title": result.title if result else None,
                "company": company.name if company else None,
                "company_id": company.id if company else None,
                "company_match": None,
                "description_chars": len(result.description or "") if result else 0,
                "evaluate_job": None,
            }

        try:
            values = parse_fields(job)
            module = _source_module(job)
            salary = parse_salary(job, values["description"], module)
            work_mode = parse_work_mode(job, values["description"], module)
            result, match = _save_result(session, job, values, salary, work_mode)
        except Exception as exc:
            session.rollback()
            pending.status = PendingJobParseRun.STATUS_FAILED
            pending.error = f"{type(exc).__name__}: {exc}"
            pending.parsed_at = datetime.now(UTC)
            session.add(pending)
            session.commit()
            log.exception("Parsing job %d (%s) failed", job.id, job.link)
            raise

        pending.status = PendingJobParseRun.STATUS_COMPLETED
        pending.error = None
        pending.parsed_at = datetime.now(UTC)
        session.commit()
        evaluate_job_id = enqueue_evaluation(result)

        company = match.company if match else None
        log.info(
            "Parsed job %d (%s): %r at %r (company %s, %s), %d chars",
            job.id,
            job.link,
            values["title"],
            values["company"],
            company.id if company else None,
            match.match_kind if match else "none",
            len(values["description"]),
        )
        return {
            "pending_id": pending.id,
            "job_id": job.id,
            "source": job.source.key,
            "title": values["title"],
            "company": company.name if company else None,
            "company_id": company.id if company else None,
            "company_match": match.match_kind if match else None,
            "description_chars": len(values["description"]),
            "salary": salary,
            "work_mode": work_mode,
            "evaluate_job": evaluate_job_id,
        }
