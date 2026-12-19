"""Lazy candidate-profile generation.

The candidate profile is derived from the work history via OpenRouter. It is not generated
up front: :func:`current_profile` is called wherever the profile is needed and regenerates
it only when it is missing or the work history changed since the latest profile was built
(tracked by ``CandidateProfile.work_history_id``, a hash of the exported work history).
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import llm_calls
from app.models import CandidateProfile, WorkHistoryEntry
from app.services.openrouter import OpenRouterError, OpenRouterService

log = logging.getLogger(__name__)


PROFILE_SYSTEM_PROMPT = (
    "You are an expert recruiter. You write candidate profiles based on the "
    "provided job history that reflects the strengths, skills and experience of the individual."
)

PROFILE_PROMPT = """\
Below is the candidate's full work history as JSON (newest entry first; a null date_end
means a current position). An entry with a "kind" of "education" or "certificate" is a
degree, course or certificate, not a position: count its subjects and skills as
knowledge the candidate has, not as years of work experience (a certificate with a null
date_end was obtained on a single date). A position with a "transition" continues the candidate's previous
position at the same employer: "promotion" for a promotion, "role_change" for another internal
move. Count such consecutive roles as one continuous employment at that employer (not as
changing jobs), and treat promotions as evidence of growth when judging seniority and the
career trajectory.

Write a comprehensive candidate profile in plain prose (no markdown headings).
Cover:

- total years of experience and the overall career trajectory;
- seniority level and the kinds of roles held;
- the skills and tools (including any technology stack), grouped by how deep and how recent the experience is;
- implied skills: tools, methods, technologies and practices that anyone holding these roles for
  this long has almost certainly used even though the work history does not list them.
  List them in a separate paragraph, introduced as skills implied by the
  roles, so they are kept apart from the explicitly listed skills;
- equivalent and transferable skills and tools the candidate could pick up quickly given their
  experience (e.g. another framework of the same family, another accounting system);
- domains and industries worked in, and the type of companies (startup, enterprise, ...);
- locations and any indication of remote or on-site work;
- notable responsibilities, achievements and areas of strength;
- the kinds of roles the candidate is a good fit for: the same role, closely related or
  adjacent roles, and sensible next steps for career growth given the work history.

Do not invent employers, job titles, dates, projects or achievements: those must come from
the work history. Implied and transferable skills may be inferred from the roles held, as
described above.

Work history:
{work_history}
"""


def latest_profile(session: Session) -> CandidateProfile | None:
    return session.scalar(select(CandidateProfile).order_by(CandidateProfile.id.desc()).limit(1))


def _month(value: date | None) -> str | None:
    return value.strftime("%b %Y") if value else None


def started_positions(session: Session) -> list[WorkHistoryEntry]:
    """The positions that make up the work experience, newest first: pending positions
    (starting in the future) are left out until they start, and so are education and
    certificates."""
    return list(
        session.scalars(
            select(WorkHistoryEntry)
            .where(WorkHistoryEntry.kind == WorkHistoryEntry.KIND_JOB, WorkHistoryEntry.date_start <= date.today())
            .order_by(WorkHistoryEntry.date_start.desc(), WorkHistoryEntry.id.desc())
        ).all()
    )


def scoring_entries(session: Session) -> list[WorkHistoryEntry]:
    """Every entry that counts when jobs are scored and matched, newest first: positions,
    education and certificates that started by today. Entries kept out of the CV
    (``exclude_from_cv``) count all the same: the flag only hides them from generated CVs."""
    return list(
        session.scalars(
            select(WorkHistoryEntry)
            .where(WorkHistoryEntry.date_start <= date.today())
            .order_by(WorkHistoryEntry.date_start.desc(), WorkHistoryEntry.id.desc())
        ).all()
    )


def _work_history_payload(session: Session) -> list[dict]:
    """The work history (``scoring_entries``) in the shape of ``GET /api/work-history/json``."""
    return work_history_payload(scoring_entries(session))


def work_history_payload(entries: list[WorkHistoryEntry]) -> list[dict]:
    """``entries`` (see ``scoring_entries``) in the shape of ``GET /api/work-history/json``.
    A position's context and skills are the user's own, or those built from its work
    journal while the user's are blank (``effective_context`` / ``effective_tech``).
    ``kind`` is included for education and certificates only and ``transition`` only when set,
    so a work history of plain positions keeps the hash it always had. ``exclude_from_cv`` is
    left out: it does not change what the candidate knows, so toggling it re-scores nothing."""
    payload = []
    for e in entries:
        item = {
            "date_start": _month(e.date_start),
            "date_end": _month(e.date_end),
            "employer": e.employer,
            "role": e.role,
            # In the form a location had before the work mode and the country were fields of their
            # own ("Hybrid, Warsaw, Poland"), so most histories keep their hash and no job is scored anew for it.
            "location": ", ".join(filter(None, ((e.work_mode or "").capitalize(), e.location, e.country))) or None,
            "tech": ", ".join(e.effective_tech),
            "context": e.effective_context,
        }
        if e.kind != WorkHistoryEntry.KIND_JOB:
            item["kind"] = e.kind
        if e.transition:
            item["transition"] = e.transition
        payload.append(item)
    return payload


def work_history_id(work_history: list[dict]) -> str | None:
    """Stable hash of the exported work history; ``None`` when it is empty."""
    if not work_history:
        return None
    blob = json.dumps(work_history, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def current_profile(session: Session, ai_service: OpenRouterService) -> tuple[CandidateProfile | None, bool]:
    """The profile to use right now, generating a new one first when needed.

    Returns ``(profile, created)``. A new profile is generated (and committed) when the work
    history is non-empty and the latest profile is missing or was built from a different
    work history. With no work history the latest profile (if any) is returned as is.
    Raises :class:`OpenRouterError` when generation fails.
    """
    latest = latest_profile(session)
    work_history = _work_history_payload(session)
    wh_id = work_history_id(work_history)
    if wh_id is None or (latest is not None and latest.work_history_id == wh_id):
        return latest, False

    log.info("Work history changed or no profile yet; generating a new candidate profile")
    prompt = PROFILE_PROMPT.format(work_history=json.dumps(work_history, indent=2))
    result = ai_service.chat(prompt, system=PROFILE_SYSTEM_PROMPT, call=llm_calls.CANDIDATE_PROFILE)
    content = result.text.strip()
    if not content:
        raise OpenRouterError("empty response from OpenRouter")

    profile = CandidateProfile(content=content, work_history_id=wh_id)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile, True


def current_profile_ids(session: Session) -> set[int]:
    """Ids of the profiles built from the *current* work history. A job scored against any
    other profile is *outdated*: the work history changed since, so it can be re-scored.

    Profiles are generated lazily (see :func:`current_profile`), so right after the work
    history is edited no profile matches it yet and every score is outdated. With an empty
    work history the latest profile (if any) counts as current."""
    wh_id = work_history_id(_work_history_payload(session))
    if wh_id is None:
        latest = latest_profile(session)
        return {latest.id} if latest is not None else set()
    return set(session.scalars(select(CandidateProfile.id).where(CandidateProfile.work_history_id == wh_id)))
