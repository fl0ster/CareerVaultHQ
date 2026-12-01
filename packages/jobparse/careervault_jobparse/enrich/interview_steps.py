"""Interview rounds described in a job description (or any text about one, such as a
recruiter's e-mail): Jev presence check -> chat extraction -> Jev faithfulness check."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from careervault_jobparse.enrich import llm as calls
from careervault_jobparse.enrich.llm import LlmClient

log = logging.getLogger(__name__)

EXTRACTION_SYSTEM = "You extract structured data from job descriptions. Answer with a single JSON object and nothing else."


def strip_fences(text: str) -> str:
    """``text`` without a surrounding Markdown code fence."""
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())


@dataclass(frozen=True)
class InterviewStep:
    """One interview round found in a job description. Maps to a planned
    ``ApplicationEvent`` (status ``INTERVIEW``, ``planned=True``): ``title`` ->
    ``ApplicationEvent.title``, ``duration_minutes`` -> ``ApplicationEvent.duration_minutes``;
    ``number`` gives the round order."""

    number: int
    title: str
    duration_minutes: int | None = None


@dataclass(frozen=True)
class InterviewStepsResult:
    """Outcome of ``extract_interview_steps``; ``steps`` is empty unless both Jev checks
    passed."""

    steps: list[InterviewStep]
    present_probability: float
    """Jev: probability that the text describes the interview process at all."""
    faithful_probability: float | None = None
    """Jev: probability that the extracted steps are stated in the text (``None`` when the
    extraction was not attempted or returned nothing)."""


INTERVIEW_STEPS_THRESHOLD = 0.5
"""Minimum Jev probability for both the presence and the faithfulness check."""
MAX_STEP_TITLE = 128

PRESENCE_QUESTION = "describes_interview_process"
PRESENCE_QUESTIONS: dict[str, dict[str, Any]] = {
    PRESENCE_QUESTION: {
        "type": "noul",
        "instructions": (
            "Does this job description describe the stages of the recruitment / interview "
            "process the candidate will go through (in any language)?"
        ),
        "criteria": {
            "true": (
                "The text names at least one concrete stage of the hiring process, e.g. an "
                "HR call, technical interview, home assignment, live coding, meeting with "
                "the team or a final interview, as a list, a sentence or a chain of steps."
            ),
            "false": (
                "The text only describes the role, requirements, benefits or company, or "
                "merely says that the candidate will be contacted / that only selected "
                "candidates will be reached, without naming any stages."
            ),
        },
    }
}

FAITHFUL_QUESTION = "steps_are_faithful"
FAITHFUL_QUESTIONS: dict[str, dict[str, Any]] = {
    FAITHFUL_QUESTION: {
        "type": "noul",
        "instructions": (
            "Do the extracted interview steps accurately reflect the recruitment process described in the job description?"
        ),
        "criteria": {
            "true": (
                "Every extracted step is stated in the text, they are in the order the text "
                "gives, no stated stage is missing and durations match the text."
            ),
            "false": (
                "A step is invented, a requirement/benefit was taken for a step, stages are "
                "missing or out of order, or a duration is not supported by the text."
            ),
        },
    }
}

EXTRACTION_PROMPT = """The job description below describes its recruitment process.
List the stages a candidate goes through, in order, as a JSON object
{{"steps": [{{"title": ..., "duration_minutes": ...}}, ...]}} where
- "title" is a short name of the stage in the language of the text (e.g. "HR call",
  "Technical interview", "Home assignment", "Rozmowa z HR"),
- "duration_minutes" is the stated length of the stage in minutes, or null when not stated.
Only include stages the text actually states; do not include the offer or the decision
itself unless the text presents it as a meeting. Do not guess.

{text}"""


def _steps_from_reply(reply: str) -> list[InterviewStep]:
    try:
        data = json.loads(strip_fences(reply))
    except ValueError:
        return []
    raw_steps = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(raw_steps, list):
        return []
    steps: list[InterviewStep] = []
    for item in raw_steps:
        if not isinstance(item, dict) or not isinstance(item.get("title"), str):
            continue
        title = " ".join(item["title"].split())[:MAX_STEP_TITLE]
        duration = item.get("duration_minutes")
        if isinstance(duration, bool) or not isinstance(duration, int | float) or duration <= 0:
            duration = None
        if title:
            steps.append(InterviewStep(len(steps) + 1, title, int(duration) if duration else None))
    return steps


def extract_interview_steps(
    llm: LlmClient,
    text: str | None,
    *,
    source: str | None = None,
    private: bool = False,
) -> InterviewStepsResult:
    """Interview rounds described in ``text`` (a job description, or any text about one such
    as a recruiter's e-mail), in three LLM steps:

    1. Jev ``noul``: does the text describe the recruitment process at all? Below
       ``INTERVIEW_STEPS_THRESHOLD`` nothing else is called and no steps are returned.
    2. Chat completion: extract the ordered stages as JSON.
    3. Jev ``noul``: are the extracted steps faithful to the text? Below the threshold the
       extraction is discarded.

    ``source`` labels the LLM calls and ``private`` is passed to them (set it for
    personal data such as e-mails). Errors of the ``LlmClient`` propagate.
    """
    if not text or not text.strip():
        return InterviewStepsResult([], 0.0)

    present = llm.decide(
        state={"job_description": text},
        questions=PRESENCE_QUESTIONS,
        call=calls.INTERVIEW_STEPS_PRESENCE,
        source=source,
        private=private,
    ).noul(PRESENCE_QUESTION)
    if present < INTERVIEW_STEPS_THRESHOLD:
        return InterviewStepsResult([], present)

    reply = llm.chat(
        EXTRACTION_PROMPT.format(text=text),
        system=EXTRACTION_SYSTEM,
        temperature=0,
        call=calls.INTERVIEW_STEPS_EXTRACT,
        source=source,
        private=private,
    )
    steps = _steps_from_reply(reply)
    if not steps:
        return InterviewStepsResult([], present)

    faithful = llm.decide(
        state={
            "job_description": text,
            "extracted_steps": [
                {"number": s.number, "title": s.title, "duration_minutes": s.duration_minutes} for s in steps
            ],
        },
        questions=FAITHFUL_QUESTIONS,
        call=calls.INTERVIEW_STEPS_FAITHFUL,
        source=source,
        private=private,
    ).noul(FAITHFUL_QUESTION)
    if faithful < INTERVIEW_STEPS_THRESHOLD:
        log.info("Discarded interview steps (faithfulness %.2f): %r", faithful, steps)
        return InterviewStepsResult([], present, faithful)
    return InterviewStepsResult(steps, present, faithful)
