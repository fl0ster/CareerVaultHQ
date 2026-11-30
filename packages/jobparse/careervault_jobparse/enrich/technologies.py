"""Technologies named in a job description, grounded in the text (precision over recall)."""

from __future__ import annotations

import json
import logging

from careervault_jobparse.enrich import llm as calls
from careervault_jobparse.enrich.interview_steps import EXTRACTION_SYSTEM, strip_fences
from careervault_jobparse.enrich.llm import LlmClient
from careervault_jobparse.text.technologies import dedupe_technologies, technology_key

log = logging.getLogger(__name__)

MAX_TECHNOLOGIES = 40
MAX_TECHNOLOGY_NAME = 64

TECHNOLOGIES_PROMPT = """List the technologies the job description below asks for or
mentions as part of the role's work: programming languages, frameworks, libraries,
databases, cloud platforms, tools, protocols and engines.
Answer with a JSON object {{"technologies": [{{"name": ..., "evidence": ...}}, ...]}} where
- "name" is the technology's name exactly as written in the text (when the text spells it
  several ways, the fullest spelling),
- "evidence" is a short fragment copied EXACTLY, character for character, from the text,
  that contains that name.
Rules:
- Only technologies literally named in the text. Never infer one from another (no
  "JavaScript" because of "React", no "Docker" because of "Kubernetes").
- Not soft skills, methodologies (Agile, Scrum), spoken languages, job titles, domains
  or generic words ("databases", "cloud", "frontend").
- Each technology once, even if spelled several ways.
- If unsure, leave it out. An empty list is a valid answer.

{text}"""


def _squash(text: str) -> str:
    return " ".join(text.lower().split())


MAX_NAME_WORDS = 4


def _names_in(fragment: str, key: str) -> bool:
    """Whether a run of whole words of ``fragment`` has the technology ``key`` (so
    "React.js," names React, but "Google" does not name Go and "C#" does not name C)."""
    words = [word.strip(",;:()[]{}\"'!?/") for word in fragment.split()]
    for start in range(len(words)):
        for end in range(start + 1, min(start + MAX_NAME_WORDS, len(words)) + 1):
            if technology_key(" ".join(words[start:end])) == key:
                return True
    return False


def _technologies_from_reply(reply: str, text: str) -> list[dict[str, str]]:
    """Grounded, de-duplicated technologies from the LLM reply. An item is kept only when
    its ``evidence`` occurs verbatim in ``text`` and names the technology; everything
    else is dropped as possibly hallucinated."""
    try:
        data = json.loads(strip_fences(reply))
    except ValueError:
        return []
    items = data.get("technologies") if isinstance(data, dict) else data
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
            log.debug("Dropped technology %r: evidence %r not in text", name, evidence)
            continue
        if not _names_in(fragment, key):
            log.debug("Dropped technology %r: not named in %r", name, evidence)
            continue
        grounded.append(name)
    return dedupe_technologies(grounded)[:MAX_TECHNOLOGIES]


def extract_technologies(llm: LlmClient, text: str | None) -> list[dict[str, str]]:
    """Technologies named in ``text`` (a job description) as
    ``[{"name": "React", "key": "react"}, ...]`` (``key`` from
    ``careervault_jobparse.text.technologies.technology_key``), in one chat completion. Precision over
    recall: the model must quote where each technology appears and every quote is checked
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
