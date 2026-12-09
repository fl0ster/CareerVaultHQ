"""LLM enrichment of a posting (technologies, interview steps), computed once on demand
and stored on the posting, so every feed client gets it afterwards without new calls."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from careervault_jobparse.enrich import extract_interview_steps, extract_technologies
from sqlalchemy.orm import Session

from careervault_job_repository.llm import OpenRouterClient
from careervault_job_repository.store import Posting

SOURCE = "scraper.enrich"


def enrich_posting(session: Session, posting: Posting, llm: OpenRouterClient) -> dict[str, Any]:
    """The posting's enrichment, computing and storing it first when it has none. LLM
    errors propagate (nothing is stored then, so a later call retries). Commits."""
    if posting.enrichment is not None:
        return posting.enrichment
    text = posting.description
    steps = extract_interview_steps(llm, text, source=SOURCE).steps
    technologies = extract_technologies(llm, text)
    posting.enrichment = {"technologies": technologies, "interview_steps": [asdict(step) for step in steps]}
    posting.enriched_at = datetime.now(UTC)
    session.commit()
    return posting.enrichment
