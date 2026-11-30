"""Parsing a manually entered job as a background (RQ) job.

Jobs from the job feed arrive parsed (``app.tasks.ingest``); only hand-entered jobs are
parsed here. ``POST /api/jobs/manual`` stores the fields as JSON (``app.tasks.parse.manual``)
on a ``Job``, inserts a ``PendingJobParseRun`` and enqueues ``parse_job(pending_id)``, which:

- copies ``title`` and ``description`` into the job's ``JobParseResult``;
- fills ``salary`` and ``work_mode`` from the description with the shared
  ``careervault_jobparse.text`` parsers (the same ones the scraper uses);
- has the company resolved by the scraper (``POST /v1/companies/resolve``) and mirrors it,
  falling back to a local match (``find_company``) when the scraper is unreachable;
- marks the pending row ``COMPLETED`` and enqueues ``app.tasks.evaluate.evaluate_parse_results``
  at the front of the queue, so the job is scored right away.

The LLM extractions (``extract_interview_steps`` into ``job_parse_results.interview_steps``,
``extract_technologies`` into ``job_parse_results.technologies``; both live in the shared
``careervault_jobparse.enrich`` package and run here through the app's ``OpenRouterService``)
are not part of the parse: they only run once the job is shortlisted, in
``app.tasks.parse.enrich.enrich_job``.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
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
from app.integrations.scraper import ScraperClient, ScraperError
from app.models import Company, Job, JobParseResult, PendingJobParseRun
from app.queue import get_queue
from app.services.companies import local_company, mirror_company_ref
from app.services.openrouter import OpenRouterLlm, OpenRouterNotConfigured, OpenRouterService
from app.tasks.evaluate import evaluate_parse_results
from app.tasks.parse import manual

log = logging.getLogger(__name__)

EVALUATE_TIMEOUT = 300
"""RQ ``job_timeout`` for the evaluation enqueued after a parse (one OpenRouter call)."""


FIELDS = ("title", "company", "description")
"""Fields of a manual job. All but ``company`` are columns of ``JobParseResult``;
``company`` is resolved to ``company_id``."""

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
    """The job cannot be parsed (no stored fields)."""


def parse_fields(job: Job) -> dict[str, str]:
    """``{field: value}`` for every field in ``FIELDS`` of a manual job."""
    try:
        return manual.fields(job.html)
    except ValueError as exc:
        raise JobParseError(f"job {job.id} has no manual fields to parse") from exc


def resolve_manual_company(
    session: Session, raw: str, client: ScraperClient | None = None
) -> tuple[Company | None, str | None]:
    """``(company, how)`` for a manually entered company name: resolved by the scraper and
    mirrored (``"feed"``), else matched or created locally (``"local"``) when the scraper is
    unreachable. ``(None, None)`` for an empty name."""
    if not raw.strip():
        return None, None
    try:
        ref = (client or ScraperClient()).resolve_company(raw)
    except ScraperError as exc:
        log.warning("Resolving company %r through the scraper failed: %s", raw, exc)
        return local_company(session, raw), "local"
    return mirror_company_ref(session, ref), "feed"


def _save_result(
    session: Session, job: Job, values: dict[str, str], client: ScraperClient | None = None
) -> tuple[JobParseResult, Company | None, str | None]:
    """Upsert the ``JobParseResult`` of ``job`` from its manual fields."""
    result = session.scalar(select(JobParseResult).where(JobParseResult.job_id == job.id))
    if result is None:
        result = JobParseResult(job_id=job.id)
        session.add(result)
    for field in TEXT_FIELDS:
        setattr(result, field, values.get(field) or None)
    description = values.get("description", "")
    result.salary = salary_from_text(description) or None
    mode = work_mode_from_text(description)
    result.work_mode = mode if mode in WORK_MODES else None
    company, how = resolve_manual_company(session, values.get("company", ""), client)
    result.company = company
    result.parsed_at = datetime.now(UTC)
    return result, company, how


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


def parse_job(pending_id: int, client: ScraperClient | None = None) -> dict[str, Any]:
    """Parse the job referenced by ``pending_job_parse_runs.id == pending_id``.

    Returns::

        {
            "pending_id": <id of the PendingJobParseRun row>,
            "job_id": <id of the parsed Job>,
            "source": "<source module name>",
            "title": "<extracted title>",
            "company": "<canonical company name, or None>",
            "company_id": <id of the canonical companies row, or None>,
            "company_match": "<feed (resolved by the scraper) | local | None>",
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
            result, company, how = _save_result(session, job, values, client)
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

        log.info(
            "Parsed job %d (%s): %r at %r (company %s, %s), %d chars",
            job.id,
            job.link,
            values["title"],
            values["company"],
            company.id if company else None,
            how or "none",
            len(values["description"]),
        )
        return {
            "pending_id": pending.id,
            "job_id": job.id,
            "source": job.source.key,
            "title": values["title"],
            "company": company.name if company else None,
            "company_id": company.id if company else None,
            "company_match": how,
            "description_chars": len(values["description"]),
            "salary": result.salary,
            "work_mode": result.work_mode,
            "evaluate_job": evaluate_job_id,
        }


PARSE_TIMEOUT = 120


def enqueue_parse_jobs(session: Session, pending: list[PendingJobParseRun], queue=None) -> list[str]:
    """Enqueue ``parse_job`` for every pending row (which must be committed already) and
    store the RQ job ids on the rows. Returns the RQ job ids."""
    if not pending:
        return []
    settings = get_settings()
    queue = queue or get_queue()
    ids: list[str] = []
    for row in pending:
        rq_job = queue.enqueue(
            parse_job,
            row.id,
            job_id=uuid.uuid4().hex,
            job_timeout=PARSE_TIMEOUT,
            result_ttl=settings.job_result_ttl,
            failure_ttl=settings.job_result_ttl,
            meta={"pending_id": row.id, "job_id": row.job_id},
            description=f"parse job {row.job_id}",
        )
        row.rq_job_id = rq_job.id
        ids.append(rq_job.id)
    session.commit()
    return ids
