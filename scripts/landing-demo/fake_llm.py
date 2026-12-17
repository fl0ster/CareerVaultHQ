"""OpenRouter without OpenRouter, for the landing-page demo: every LLM call the app makes is
answered from the canned demo data (``demo_data``), so the real API and worker run every flow
(CV import, tailoring, the work journal) for free and the same way each time.

``install()`` replaces ``OpenRouterService.chat`` and ``.decide`` in this process. Call it
before the API or the worker starts; a call it has no answer for raises, so a flow that
needs a new answer shows up in the logs instead of silently getting nonsense."""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any

import demo_data as demo

from app.services.openrouter import ChatResult, DecisionResult, OpenRouterError, OpenRouterService, Usage

# Each call costs a believable fraction of a cent, so the Cost page has something to show.
CHAT_COST = 0.0004
DECISION_COST = 0.0001


def _position_json(message: str, heading: str) -> dict[str, Any]:
    """The position a CV step was asked about (the JSON after ``heading:``)."""
    _, _, rest = message.partition(f"{heading}:\n")
    try:
        return json.loads(rest)
    except ValueError:
        return {}


def _position(employer: str | None, role: str | None) -> dict[str, Any] | None:
    return next((p for p in demo.POSITIONS if p["employer"] == employer and p["role"] == role), None)


def _position_by_context(context: str | None) -> dict[str, Any] | None:
    first = (context or "").strip().splitlines()[0:1]
    return next((p for p in demo.POSITIONS if first and p["context"].startswith(first[0])), None)


def _notes(prompt: str) -> list[str]:
    """The note texts of a journal prompt (``- YYYY-MM-DD: note`` lines)."""
    return [m.group(1).strip() for m in re.finditer(r"^- \d{4}-\d{2}-\d{2}: (.+)$", prompt, re.MULTILINE)]


def _polish(note: str) -> list[str]:
    """A note's CV-style lines: one per sentence (a note can join picked suggestions and a line)."""
    sentences = [s for s in re.split(r"(?<=\.)\s+", note) if s]
    return [
        next((line for start, line in demo.JOURNAL_POLISH.items() if s.startswith(start)), s.rstrip(".")) for s in sentences
    ]


def _cv_import() -> str:
    def month(d) -> str:
        return f"{d.year:04d}-{d.month:02d}" if d else "present"

    return json.dumps(
        {
            "first_name": demo.DETAILS["first_name"],
            "last_name": demo.DETAILS["last_name"],
            "email": demo.DETAILS["email"],
            "phone": demo.DETAILS["phone"],
            "website": "",
            "github": "",
            "linkedin": "",
            "location": demo.DETAILS["location"],
            "summary": demo.SUMMARY,
            "skills": demo.SKILLS,
            "languages": demo.DETAILS["languages"],
            "work_history": [
                {
                    "employer": p["employer"],
                    "role": p["role"],
                    "location": p["location"],
                    "date_start": month(p["start"]),
                    "date_end": month(p["end"]),
                    "tech": p["tech"],
                    "context": p["context"],
                    "transition": p["transition"] or "",
                }
                for p in demo.POSITIONS
            ],
            "education": [
                {
                    "degree": e["degree"],
                    "institution": e["institution"],
                    "date_start": month(e["start"]),
                    "date_end": month(e["end"]),
                    "note": e["note"],
                }
                for e in demo.EDUCATION
            ],
            "certifications": [
                {"name": c["name"], "issuer": c["issuer"], "date_start": month(c["start"]), "date_end": ""}
                for c in demo.CERTIFICATES
            ],
        }
    )


def _job(title: str | None) -> dict[str, Any] | None:
    """The demo listing titled ``title``, seeded or incoming."""
    return next((j for j in demo.JOBS + demo.INCOMING_JOBS if title and j["title"] == title), None)


def _chat(key: str, prompt: str, system: str) -> str:
    if key == "cv_import":
        return _cv_import()
    if key == "candidate_profile":
        return demo.CANDIDATE_PROFILE
    if key == "job_score_explanation":
        title = re.search(r"^Job title: (.+)$", prompt, re.MULTILINE)
        job = _job(title.group(1).strip() if title else None)
        return job["explanation"] if job else "Your backend experience matches most of what this role asks for."
    if key == "cv_context":
        entry = _position_json(prompt, "WORK HISTORY POSITION")
        position = _position(entry.get("employer"), entry.get("role"))
        return position["tailored"] if position and "tailored" in position else (entry.get("context") or "")
    if key == "cv_tech":
        entry = _position_json(prompt, "TECHNOLOGY AND CONTEXT")
        position = _position_by_context(entry.get("context"))
        return position.get("tailored_tech", entry.get("tech", "")) if position else entry.get("tech", "")
    if key == "cv_early":
        entry = _position_json(prompt, "EARLIER POSITION")
        position = _position(entry.get("employer"), entry.get("role"))
        if position and "condensed" in position:
            return position["condensed"]
        context = (entry.get("context") or "").lstrip("- ").splitlines()
        return context[0] if context else ""
    if key == "cv_categories":
        return json.dumps([{"category": name, "technologies": techs} for name, techs in demo.TECH_CATEGORIES])
    if key == "cv_summary":
        return (
            "Senior backend engineer with ten years in Python, building billing and payment platforms "
            "on Kafka, PostgreSQL and AWS, and mentoring the developers around them."
        )
    if key == "cv_role":
        return "Senior Backend Engineer"
    if key == "cv_core_tech":
        return '["Python", "Kafka"]'
    if key == "journal_month_summary":
        notes = _notes(prompt)
        named = [t for t in demo.JOURNAL_TECH if any(t in n for n in notes)]
        return json.dumps(
            {
                "summary": next(
                    (text for start, text in demo.JOURNAL_MONTH_SUMMARIES if any(start in n for n in notes)),
                    "Kept the billing platform reliable and moving forward.",
                ),
                "accomplishments": [line for n in notes for line in _polish(n)][:8],
                "tech": named,
            }
        )
    if key == "journal_role_context":
        return (
            "Owns billing reliability at a payments platform: automatic retries for failed card payments, "
            "invoice rendering moved to workers, Kafka alerting and PostgreSQL upgrades, while interviewing "
            "and mentoring backend developers."
        )
    if key == "journal_suggestions":
        return json.dumps({"suggestions": demo.JOURNAL_SUGGESTIONS})
    if key == "offer_career_growth":
        # In the demo worker the assessment takes a moment, as a real one would: the tracking
        # clip opens the Offers page while it is still being written.
        time.sleep(float(os.environ.get("LANDING_DEMO_GROWTH_DELAY", "0")))
        company = re.search(r"^Company: (.+)$", prompt, re.M)
        job = next((j for j in demo.JOBS if company and j["company"] == company.group(1).strip()), None)
        return json.dumps(
            (job or {}).get("growth")
            or {
                "score": 6,
                "verdict": "Step up",
                "recommendation": "Recommended: the role builds on your backend work and widens its scope.",
            }
        )
    if key == "interview_prep":
        return _interview_prep(prompt)
    raise OpenRouterError(f"landing demo: no canned answer for the chat call {key!r}")


def _interview_prep(prompt: str) -> str:
    """A prep sheet for the round in ``prompt``: a probe per numbered CV line, citing the first
    journal note that shares a word with it, and the usual questions for the round type."""
    points = re.findall(r"^(\d+)\. \((.+?)\) (.+)$", prompt, re.M)
    notes = re.findall(r"^\[(\d+)\] [\d-]+, .+?: (.+)$", prompt, re.M)

    def cite(*words: str) -> list[int]:
        return [int(i) for i, body in notes if any(w.casefold() in body.casefold() for w in words)][:2]

    probes = []
    for number, _where, text in points:
        words = [w for w in re.findall(r"[A-Za-z]{5,}", text) if w.casefold() not in {"which", "their", "across"}]
        probes.append(
            {
                "point": int(number),
                "question": f"Walk me through this: what exactly was your part in \"{text[:60].rstrip('.')}\"?",
                "answer": "I owned it end to end: I scoped it, wrote the first version and brought the team along.",
                "journal": cite(*words[:4]),
            }
        )
    round_type = (re.search(r"^Round type: (.+)$", prompt, re.M) or [None, ""])[1]
    likely = [
        {
            "question": "Tell me about an incident you handled.",
            "answer": "Failed card payments piled up after a provider outage; I added automatic retries and alerting.",
            "journal": cite("retr", "alert"),
        },
        {
            "question": "How do you bring a new developer up to speed?",
            "answer": "Pairing on a real ticket in the first week, then reviews with the why written down.",
            "journal": cite("mentor", "onboard"),
        },
        {
            "question": "Tell me about a time you disagreed with your manager.",
            "answer": "Say what was at stake, how you made your case and what you agreed on: [your example]",
            "journal": [],
        },
    ]
    return json.dumps(
        {
            "probes": probes,
            "gaps": [
                {
                    "requirement": "Kubernetes in production",
                    "answer": "Say plainly you have run services on ECS, not Kubernetes, and that the concepts carry over.",
                }
            ],
            "likely": likely,
            "ask_them": [
                f"What does a strong first three months look like after this {round_type or 'round'}?",
                "How is on-call shared across the backend team?",
                "Which part of the payments platform needs the most care right now?",
            ],
        }
    )


def _decide(key: str, state: Any, questions: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    def noul(p: float) -> dict[str, Any]:
        return {"type": "noul", "noul": p}

    if key == "cv_relevance":
        role = (state or {}).get("past_role", {})
        position = _position(role.get("employer"), role.get("role"))
        return {name: noul(position["relevance"] if position else 0.5) for name in questions}
    if key == "job_evaluation":
        job = _job(((state or {}).get("job") or {}).get("title"))
        return {name: noul(job["p"] if job else 0.5) for name in questions}
    if key == "job_location":
        return {name: noul(0.97) for name in questions}
    if key == "job_category_fit":
        return {name: noul(demo.CATEGORY_FIT.get(name, 0.05)) for name in questions}
    # Truthfulness checks and the like: confident yes.
    return {name: noul(0.95) if q.get("type") == "noul" else {"type": "refusal"} for name, q in questions.items()}


def install() -> None:
    """Answer every OpenRouter call in this process from the demo data."""

    def chat(self, prompt=None, *, call, messages=None, system=None, **_kwargs) -> ChatResult:
        if messages:
            system = next((m["content"] for m in messages if m["role"] == "system"), system)
            prompt = next((m["content"] for m in reversed(messages) if m["role"] == "user"), prompt)
        text = _chat(call.key, prompt or "", system or "")
        return ChatResult(text=text, model="landing-demo", usage=Usage(cost=CHAT_COST), raw={})

    def decide(self, *, state, questions, call, **_kwargs) -> DecisionResult:
        answers = _decide(call.key, state, questions)
        return DecisionResult(answers=answers, model="landing-demo", usage=Usage(cost=DECISION_COST), raw={})

    OpenRouterService.chat = chat
    OpenRouterService.decide = decide
