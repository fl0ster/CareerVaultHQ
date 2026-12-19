"""Hard skills named in a job description (in any profession), grounded in the text (precision over recall)."""

from __future__ import annotations

import json
import logging

from pica_jobparse.enrich import llm as calls
from pica_jobparse.enrich.interview_steps import EXTRACTION_SYSTEM, strip_fences
from pica_jobparse.enrich.llm import LlmClient
from pica_jobparse.text.technologies import dedupe_technologies, technology_key

log = logging.getLogger(__name__)

MAX_TECHNOLOGIES = 40
MAX_TECHNOLOGY_NAME = 64

TECHNOLOGIES_PROMPT = """List the hard skills the job description below asks for or mentions
as part of the role's work, whatever the profession: technologies, software and tools,
equipment, methods, techniques, standards and specialist knowledge. For example "Python",
"PostgreSQL", "Kubernetes" for a developer; "Excel", "IFRS", "financial modelling" for an
accountant; "wound care", "triage" for a nurse; "SEO", "Google Analytics" for a marketer;
"TIG welding", "CNC", "forklift operation" for a trade.
Answer with a JSON object {{"skills": [{{"name": ..., "evidence": ...}}, ...]}} where
- "name" is the skill's name exactly as written in the text (when the text spells it several
  ways, the fullest spelling): a short name of 1 to 5 words without commas, never a sentence
  or a whole requirement,
- "evidence" is one run of consecutive words copied EXACTLY, character for character, from
  the text, that contains that name. Never join separate parts of the text or skip words
  between them: for "Kafka" in "Nice to have: Spark, Kafka" quote "Spark, Kafka", not
  "Nice to have: Kafka". When in doubt, quote just the name.
Rules:
- Only skills literally named in the text. Never infer one from another (no "JavaScript"
  because of "React", no "bookkeeping" because of "accountant").
- Not soft skills (communication, teamwork, leadership), degrees, certificates or licences,
  spoken languages, job titles, industries, benefits or generic words ("databases",
  "cloud", "experience", "administration").
- Each skill once, even if spelled several ways.
- If unsure, leave it out. An empty list is a valid answer.

{text}"""


def _squash(text: str) -> str:
    return " ".join(text.lower().split())


MAX_NAME_WORDS = 6


def _names_in(fragment: str, key: str) -> bool:
    """Whether a run of whole words of ``fragment`` has the skill ``key`` (so
    "React.js," names React, but "Google" does not name Go and "C#" does not name C).
    A slash is read both ways: "CI/CD" is one name, "IFRS/GAAP" also two."""
    for variant in (fragment, fragment.replace("/", " ")):
        words = [word.strip(",;:()[]{}\"'!?/") for word in variant.split()]
        for start in range(len(words)):
            for end in range(start + 1, min(start + MAX_NAME_WORDS, len(words)) + 1):
                if technology_key(" ".join(words[start:end])) == key:
                    return True
    return False


def _technologies_from_reply(reply: str, text: str) -> list[dict[str, str]]:
    """Grounded, de-duplicated skills from the LLM reply. An item is kept only when
    its ``evidence`` occurs verbatim in ``text`` and names the skill; everything
    else is dropped as possibly hallucinated."""
    try:
        data = json.loads(strip_fences(reply))
    except ValueError:
        return []
    items = data.get("skills") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    haystack = _squash(text)
    grounded: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name, evidence = item.get("name"), item.get("evidence")
        if not isinstance(name, str) or not isinstance(evidence, str):
            continue
        name = " ".join(name.split())[:MAX_TECHNOLOGY_NAME]
        fragment = _squash(evidence)
        key = technology_key(name)
        if not key or not fragment or fragment not in haystack:
            log.debug("Dropped skill %r: evidence %r not in text", name, evidence)
            continue
        if not _names_in(fragment, key):
            log.debug("Dropped skill %r: not named in %r", name, evidence)
            continue
        grounded.append(name)
    return dedupe_technologies(grounded)[:MAX_TECHNOLOGIES]


def extract_technologies(llm: LlmClient, text: str | None) -> list[dict[str, str]]:
    """Hard skills named in ``text`` (a job description) as
    ``[{"name": "React", "key": "react"}, ...]`` (``key`` from
    ``pica_jobparse.text.technologies.technology_key``), in one chat completion. Precision over
    recall: the model must quote where each skill appears and every quote is checked
    against the text, so nothing absent from the description is returned.

    Errors of the ``LlmClient`` propagate."""
    if not text or not text.strip():
        return []
    reply = llm.chat(
        TECHNOLOGIES_PROMPT.format(text=text),
        system=EXTRACTION_SYSTEM,
        temperature=0,
        call=calls.PARSE_TECHNOLOGIES,
    )
    return _technologies_from_reply(reply, text)
