"""Resolving a company name from a job page to a canonical ``Company``.

Pipeline (unchanged from the app it was moved from):

1. normalise the spelling (``careervault_jobparse.text.company.normalize_company_name``)
2. look it up in ``company_aliases``
3. look it up in ``companies.normalized_name``
4. fuzzy match it against every canonical name and alias (``FUZZY_THRESHOLD``)
5. otherwise create a new canonical row

The raw spelling is always stored as an alias, so the next identical spelling is resolved by
step 2. Every new company or alias is logged in ``company_changes`` for the mirror feed.
"""

from __future__ import annotations

from dataclasses import dataclass

from careervault_jobparse.text.company import normalize_company_name, similarity
from sqlalchemy import select
from sqlalchemy.orm import Session

from careervault_scraper.store import Company, CompanyAlias, CompanyChange

FUZZY_THRESHOLD = 0.85
"""Minimum ``similarity`` (0-1) for a fuzzy match to be accepted."""

FUZZY_MIN_LENGTH = 4
"""Normalised names shorter than this are never fuzzy matched; they must match exactly."""

MATCH_ALIAS = "alias"
"""``CompanyMatch.match_kind`` when the spelling was found in ``company_aliases``."""


@dataclass(frozen=True)
class CompanyMatch:
    company: Company
    match_kind: str
    """``MATCH_ALIAS`` or one of ``CompanyAlias.MATCH_EXACT`` / ``MATCH_FUZZY`` / ``MATCH_NEW``."""
    similarity: float | None = None
    created: bool = False


def _find_fuzzy(session: Session, normalized: str, threshold: float) -> tuple[int, float] | None:
    if len(normalized) < FUZZY_MIN_LENGTH:
        return None
    candidates = session.execute(
        select(Company.id, Company.normalized_name).union_all(select(CompanyAlias.company_id, CompanyAlias.normalized_alias))
    ).all()
    best: tuple[int, float] | None = None
    for company_id, candidate in candidates:
        score = similarity(normalized, candidate)
        if score >= threshold and (best is None or score > best[1]):
            best = (company_id, score)
    return best


def resolve_company(
    session: Session,
    raw_name: str | None,
    *,
    source_key: str | None = None,
    threshold: float = FUZZY_THRESHOLD,
) -> CompanyMatch | None:
    """Map ``raw_name`` to its canonical ``Company``, adding rows as needed (the caller
    commits). ``None`` when the name is empty after normalisation."""
    normalized = normalize_company_name(raw_name or "")
    if not normalized:
        return None
    raw = (raw_name or "").strip()

    alias = session.scalar(select(CompanyAlias).where(CompanyAlias.normalized_alias == normalized))
    if alias is not None:
        return CompanyMatch(alias.company, MATCH_ALIAS, alias.similarity)

    company = session.scalar(select(Company).where(Company.normalized_name == normalized))
    if company is not None:
        kind, score, created = CompanyAlias.MATCH_EXACT, None, False
    elif (fuzzy := _find_fuzzy(session, normalized, threshold)) is not None:
        company = session.get(Company, fuzzy[0])
        assert company is not None
        kind, score, created = CompanyAlias.MATCH_FUZZY, fuzzy[1], False
    else:
        company = Company(name=raw, normalized_name=normalized)
        session.add(company)
        kind, score, created = CompanyAlias.MATCH_NEW, None, True

    session.add(
        CompanyAlias(
            company=company,
            alias=raw,
            normalized_alias=normalized,
            match_kind=kind,
            similarity=score,
            source_key=source_key,
        )
    )
    session.flush()
    session.add(CompanyChange(company_id=company.id))
    session.flush()
    return CompanyMatch(company, kind, score, created)
