"""Assessing an offered role as a career move, as a background (RQ) job.

When an application reaches ``OFFER`` (``app.api.routes.applications`` calls
:func:`enqueue_career_growth` after every change that can make it the current state), its
``Application.career_growth`` is marked ``queued`` and :func:`assess_career_growth` is put on
the queue. The task gives the chat model the work history (the same export the candidate
profile is built from) and the job posting, and asks whether taking the role is a sensible
move: does it make the CV stronger, does it offer growth, or is it sideways or a step back.
A role that is no step up but could be held as a second job alongside the current one
(remote, async, a familiar stack, low ramp-up) is reported as an overemployment opportunity.
The answer is a 1-10 score, a short verdict and a recommendation addressed to the user.

The assessment is tied to the work history it was made against (``work_history_id``, the
hash of ``candidate_profile._work_history_payload``): once the work history changes it is
reported ``outdated`` and the next trigger (or the retry endpoint) queues a new one.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job as RqJob
from sqlalchemy.orm import Session

from app import llm_calls
from app.config import Settings, get_settings
from app.db import session_factory
from app.models import Application
from app.services.applications import OFFER_STATUS
from app.services.candidate_profile import _work_history_payload, work_history_id
from app.services.llm_access import llm_available
from app.services.openrouter import OpenRouterError, OpenRouterService

log = logging.getLogger(__name__)

QUEUED = "queued"
DONE = "done"
FAILED = "failed"

ASSESS_TIMEOUT = 300
"""RQ ``job_timeout`` (seconds): a single chat call."""
MAX_DESCRIPTION_CHARS = 12_000
"""Longer job descriptions are cut: the responsibilities are almost always near the top."""
MAX_RECOMMENDATION_CHARS = 800
OVEREMPLOYMENT = "Overemployment opportunity"
VERDICTS = ("Strong step up", "Step up", "Sideways", "Step back", OVEREMPLOYMENT)

SYSTEM = (
    "You are a career advisor. You assess whether accepting a job offer is a sensible career "
    "move for a candidate, judged against their work history. Consider whether the role would "
    "make their CV stronger (more seniority, wider scope or ownership, a stronger employer or "
    "domain, in-demand technologies) and whether it offers growth (new responsibilities, skills "
    "or technologies they have not used yet), or whether it is a sideways move or a step back. "
    "Also consider whether the role is a good candidate for overemployment: a secondary role "
    "held simultaneously with the candidate's current job (fully remote, asynchronous, few "
    "meetings, no exclusivity or on-call demands, a stack and domain they already know so it "
    "needs little ramp-up). Ignore salary and benefits; consider location only as far as "
    "remote work matters for holding a second role. Answer with a single JSON object and "
    "nothing else."
)
PROMPT = """\
Assess the offered role against the candidate's work history and answer with a JSON object
{{"score": ..., "verdict": ..., "recommendation": ...}} where
- "score" is an integer from 1 to 10: 1-3 a step back, 4-5 a sideways move, 6-7 a step up,
  8-10 a strong step up for the candidate's career,
- "verdict" is exactly one of {verdicts}. Use "{overemployment}" instead of "Sideways" or
  "Step back" when the role adds little to the CV but is a good candidate for a secondary
  role held simultaneously with the candidate's current job: fully remote, asynchronous or
  flexible hours, few meetings, no exclusivity, on-call or relocation demands, and a stack
  and domain the candidate already knows well so it needs little ramp-up. The score still
  rates the role as a career move,
- "recommendation" is 2-3 short sentences (at most 70 words) addressed to the candidate as
  "you". Write it as a recommendation, not as a personal opinion: start with
  "Recommended:" or "Not recommended:" (or "Recommended with caution:"), never write "I",
  "I think" or "in my opinion" (for "{overemployment}" start with "Recommended as a second
  role:" or "Recommended with caution as a second role:"). Name the concrete facts it rests on: what the role adds to the
  CV or the growth it offers compared with the work history, and what it does not. Plain text,
  no lists or markdown.

Candidate's work history (newest first; an entry with a "kind" of "education" or
"certificate" is a degree, course or certificate, not a position: it shows knowledge, not work
experience):
{work_history}

Offered role: {title}
Company: {company}
Technologies: {technologies}
Job description:
{description}
"""


# --------------------------------------------------------------------------- prompt and reply


def build_prompt(work_history: list[dict], application: Application) -> str:
    parsed = application.job_parse_result
    technologies = ", ".join(t.get("name", "") for t in parsed.technologies or [] if t.get("name"))
    return PROMPT.format(
        verdicts=", ".join(f'"{v}"' for v in VERDICTS),
        overemployment=OVEREMPLOYMENT,
        work_history=json.dumps(work_history, indent=2, ensure_ascii=False),
        title=parsed.title or "(unknown)",
        company=parsed.company.name if parsed.company is not None else "(unknown)",
        technologies=technologies or "(not listed)",
        description=(parsed.description or "(no description)")[:MAX_DESCRIPTION_CHARS],
    )


def _strip_fences(text: str) -> str:
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())


def parse_reply(reply: str) -> dict[str, Any] | None:
    """``{"score", "verdict", "recommendation"}`` read from the model's reply; ``None`` when it
    is not valid JSON, the score is not an integer from 1 to 10, the verdict is not one of
    ``VERDICTS`` or the recommendation is empty."""
    try:
        data = json.loads(_strip_fences(reply))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    score = data.get("score")
    if isinstance(score, float) and score.is_integer():
        score = int(score)
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 10:
        return None
    verdict = next((v for v in VERDICTS if v.casefold() == str(data.get("verdict", "")).strip().casefold()), None)
    text = data.get("recommendation")
    text = " ".join(text.split())[:MAX_RECOMMENDATION_CHARS] if isinstance(text, str) else ""
    if verdict is None or not text:
        return None
    return {"score": score, "verdict": verdict, "recommendation": text}


# --------------------------------------------------------------------------- the task


def assess(session: Session, application: Application, service: OpenRouterService, rq_job_id: str) -> Application | None:
    """Assess ``application`` (see the module docstring) and store the result, unless the
    assessment was superseded (another ``rq_job_id`` queued meanwhile) or the application was
    deleted; ``None`` then. Commits."""
    application_id = application.id
    work_history = _work_history_payload(session)
    try:
        reply = service.chat(
            build_prompt(work_history, application),
            system=SYSTEM,
            temperature=0.2,
            max_tokens=400,
            call=llm_calls.OFFER_CAREER_GROWTH,
        ).text
    except OpenRouterError as exc:
        log.warning("Could not assess the career growth of application %d: %s", application_id, exc)
        result: dict[str, Any] = {"status": FAILED, "error": f"the model could not be reached: {exc}"}
    else:
        data = parse_reply(reply)
        if data is None:
            log.warning("Invalid career-growth reply for application %d: %r", application_id, reply[:500])
            result = {"status": FAILED, "error": "the model returned an invalid assessment"}
        else:
            result = {"status": DONE, **data, "generated_at": datetime.now(UTC).isoformat()}
    # Re-read the application: it may have been deleted, or a newer assessment queued.
    session.expire_all()
    application = session.get(Application, application_id)
    if application is None or (application.career_growth or {}).get("rq_job_id") != rq_job_id:
        return None
    application.career_growth = {
        "rq_job_id": rq_job_id,
        "work_history_id": work_history_id(work_history),
        **result,
    }
    session.commit()
    return application


def assess_career_growth(application_id: int, rq_job_id: str) -> dict[str, Any]:
    """RQ entry point: :func:`assess` the application ``application_id``."""
    with session_factory()() as session:
        application = session.get(Application, application_id)
        if application is not None:
            application = assess(session, application, OpenRouterService(session), rq_job_id)
        if application is None:
            log.info("Career-growth assessment %s of application %d is gone or superseded", rq_job_id, application_id)
            return {"application_id": application_id, "status": None}
        return {"application_id": application_id, "status": application.career_growth["status"]}


# --------------------------------------------------------------------------- queueing


def is_offer(application: Application) -> bool:
    current = application.current_event
    return current is not None and current.status.key == OFFER_STATUS


def is_outdated(assessment: dict | None, current_work_history_id: str | None) -> bool:
    """Made against another work history than the current one (``current_work_history_id``)."""
    return bool(assessment) and assessment.get("work_history_id") != current_work_history_id


def enqueue_career_growth(
    session: Session,
    queue: Queue,
    application: Application,
    settings: Settings | None = None,
    *,
    force: bool = False,
) -> bool:
    """Queue :func:`assess_career_growth` for ``application`` when it is in ``OFFER``, the work
    history is not empty, the LLM is available (``app.services.llm_access``) and no assessment is queued or already made
    against the current work history (``force`` re-queues a finished one anyway). When the queue
    is unreachable the assessment is marked ``failed`` instead of raising. Commits; returns
    whether a job was queued."""
    settings = settings or get_settings()
    if not is_offer(application) or not llm_available(session, settings):
        return False
    wh_id = work_history_id(_work_history_payload(session))
    if wh_id is None:
        return False
    current = application.career_growth or {}
    if current.get("status") == QUEUED:
        return False
    if not force and current and current.get("work_history_id") == wh_id:
        return False
    rq_job_id = uuid.uuid4().hex
    # Keep the previous result visible (marked outdated) while the new one is made.
    previous = {k: current[k] for k in ("score", "verdict", "recommendation", "generated_at") if k in current}
    application.career_growth = {
        **previous,
        "status": QUEUED,
        "rq_job_id": rq_job_id,
        "work_history_id": current.get("work_history_id"),
    }
    session.commit()
    try:
        queue.enqueue(
            assess_career_growth,
            application.id,
            rq_job_id,
            job_id=rq_job_id,
            job_timeout=ASSESS_TIMEOUT,
            result_ttl=settings.job_result_ttl,
            failure_ttl=settings.job_result_ttl,
            meta={"application_id": application.id},
            description=f"assess the career growth of application {application.id}",
        )
    except Exception:
        log.exception("Could not enqueue the career-growth assessment of application %d", application.id)
        application.career_growth = {**application.career_growth, "status": FAILED, "error": "the queue is unreachable"}
        session.commit()
        return False
    return True


def reconcile_career_growth(session: Session, queue: Queue, application: Application) -> None:
    """An assessment the worker lost (killed by the RQ timeout, worker crashed) stays
    ``queued`` in the database; pick the failure up from RQ when it is visible there."""
    assessment = application.career_growth or {}
    if assessment.get("status") != QUEUED or not assessment.get("rq_job_id"):
        return
    try:
        rq_job = RqJob.fetch(assessment["rq_job_id"], connection=queue.connection)
    except NoSuchJobError:
        return
    except Exception:  # Redis unreachable: show what the database knows
        log.debug("Could not fetch RQ job %s", assessment["rq_job_id"], exc_info=True)
        return
    if rq_job.get_status(refresh=False) == "failed":
        latest = rq_job.latest_result()
        trace = (latest.exc_string if latest is not None else None) or ""
        error = (trace.strip().splitlines() or ["worker failed"])[-1]
        application.career_growth = {**assessment, "status": FAILED, "error": error}
        session.commit()
