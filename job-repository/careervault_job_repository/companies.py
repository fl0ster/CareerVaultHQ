"""Companies by deterministic key: ``careervault_jobparse.text.company.company_key`` of the
name (normalised, legal form dropped) is the id, so independent scrapers and the app agree on
it without coordinating. Spellings that differ beyond that (typos, abbreviations) are
different companies."""

from __future__ import annotations

from careervault_jobparse.text.company import company_key
from sqlalchemy.orm import Session

from careervault_job_repository.store import Company


def company_for(session: Session, raw_name: str | None) -> Company | None:
    """The company named ``raw_name``, created (with that spelling as its name) on first
    sight; flushed, not committed. ``None`` for an empty name."""
    key = company_key(raw_name)
    if key is None:
        return None
    company = session.get(Company, key)
    if company is None:
        company = Company(key=key, name=(raw_name or "").strip())
        session.add(company)
        session.flush()
    return company
