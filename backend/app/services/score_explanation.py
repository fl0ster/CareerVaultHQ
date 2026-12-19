"""Explaining a job's relevance score in a few sentences, on the user's request.

The score itself comes from the decisions API (``app.tasks.evaluate``), which answers with
a probability only. ``explain_evaluation`` asks the chat model why the job scored the way
it did against the candidate profile the score was made with, and stores the answer on the
``JobEvaluation`` row: one explanation per (parsed job, candidate profile) pair, reused
until the work history changes and the job is re-scored. A job the location check scored 0
before such jobs were scored too (a placeholder ``0`` with a failed ``location_probability``),
or that the work-mode filter scored 0 before excluded jobs were scored too
(``work_mode_excluded`` without a ``settings_key``), gets a fixed explanation without a chat call; the
career-growth level the job was scored with (``JobEvaluation.growth_reach``) is passed on
so the explanation judges by the same standard.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app import llm_calls
from app.config import get_settings
from app.models import JobEvaluation
from app.services.openrouter import OpenRouterError, OpenRouterService
from app.services.relevance import location_excluded

MAX_DESCRIPTION_CHARS = 12_000
"""Longer job descriptions are cut: the requirements are almost always near the top."""

SYSTEM = (
    "You explain to a job seeker why a job posting was scored as a good or poor match for "
    "them. You get the candidate's profile, the job posting and the verdict. Answer in 2-3 "
    "short sentences (at most 60 words), addressing the candidate as 'you'. Name the concrete "
    "experience, skills or tools of the candidate that match the job's requirements, "
    "and the required ones the candidate is missing. Do not count as missing a skill that the "
    "candidate's roles clearly imply (e.g. REST APIs for a mobile developer, Excel for an accountant) or that an "
    "equivalent skill or tool they know covers. Base the answer on the verdict: for a "
    "good match lead with what matches, for a poor match lead with what is missing. Ignore "
    "salary and location. Plain text only: no lists, headings or markdown."
)

LOCATION_EXPLANATION = (
    "This posting only accepts candidates living or authorised to work in certain countries, "
    "and the country in your personal details is not among them, so it was not scored on skills."
)

WORK_MODE_LABELS = {"remote": "remote", "hybrid": "hybrid", "office": "on-site"}

GROWTH_REACH_STANDARDS = {
    0: "The candidate asked for roles matching their current skills exactly: judge strictly "
    "and do not credit skills they would still have to learn.",
    1: "The candidate asked for roles close to their current skills: credit only direct "
    "equivalents of the skills and tools they know.",
    2: "The candidate asked for a balance between their current skills and quick ramp-up.",
    3: "The candidate is open to roles their experience transfers to with a short ramp-up.",
    4: "The candidate is open to reskilling: credit transferable experience and adjacent roles "
    "they could grow into within a few months.",
}


def work_mode_explanation(work_mode: str | None) -> str:
    label = WORK_MODE_LABELS.get(work_mode or "", work_mode or "this kind of")
    return (
        f"This is a {label} role, and {label} work is unchecked in the job-matching settings of your "
        "personal details, so it was filtered out without being scored on skills."
    )


def _verdict(probability: float, threshold: float) -> str:
    if probability >= threshold:
        strength = "a strong" if probability >= (1 + threshold) / 2 else "a reasonable"
        return f"{strength} match ({probability:.0%} likely to be a good fit)"
    strength = "a poor" if probability < threshold / 2 else "a weak"
    return f"{strength} match ({probability:.0%} likely to be a good fit)"


def build_prompt(evaluation: JobEvaluation, threshold: float) -> str:
    parsed = evaluation.job_parse_result
    description = (parsed.description or "")[:MAX_DESCRIPTION_CHARS]
    company = parsed.company.name if parsed.company is not None else "unknown"
    return (
        f"Candidate profile:\n{evaluation.candidate_profile.content}\n\n"
        f"Job title: {parsed.title or 'unknown'}\n"
        f"Company: {company}\n"
        f"Job description:\n{description}\n\n"
        f"Verdict: {_verdict(evaluation.match_probability, threshold)}.\n"
        f"{_standard(evaluation)}"
        "Explain why."
    )


def _standard(evaluation: JobEvaluation) -> str:
    standard = GROWTH_REACH_STANDARDS.get(evaluation.growth_reach) if evaluation.growth_reach is not None else None
    return f"{standard}\n" if standard else ""


def explain_evaluation(session: Session, service: OpenRouterService, evaluation: JobEvaluation, threshold: float) -> str:
    """The stored explanation of ``evaluation``, generated (and saved) first when missing.
    Raises ``OpenRouterError`` when the chat call fails."""
    if evaluation.explanation:
        return evaluation.explanation
    if evaluation.work_mode_excluded and evaluation.settings_key is None:
        # An old placeholder 0 for a job filtered out by its work mode, never scored.
        evaluation.explanation = work_mode_explanation(evaluation.job_parse_result.work_mode)
        session.commit()
        return evaluation.explanation
    if evaluation.match_probability == 0 and location_excluded(
        evaluation.location_probability, get_settings().location_match_threshold
    ):
        # An old placeholder 0 from the location check, never scored on skills: no LLM call needed.
        evaluation.explanation = LOCATION_EXPLANATION
        session.commit()
        return LOCATION_EXPLANATION
    reply = service.chat(
        build_prompt(evaluation, threshold),
        system=SYSTEM,
        temperature=0.2,
        max_tokens=200,
        call=llm_calls.JOB_SCORE_EXPLANATION,
    )
    text = " ".join(reply.text.split())
    if not text:
        raise OpenRouterError("the model returned an empty explanation")
    evaluation.explanation = text
    session.commit()
    return text
