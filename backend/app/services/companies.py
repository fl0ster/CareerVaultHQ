"""Companies: a mirror of the job feed's canonical companies, plus local read-only matching.

The scraper resolves every company spelling it sees to a canonical company (alias, exact,
fuzzy, new) and publishes them; ``mirror_company`` upserts one into:

- ``companies`` - the canonical record (``feed_id`` is the scraper's id; ``notes``/``tag``
  are ours)
- ``company_aliases`` - every spelling the scraper mapped to it

``find_company`` matches a name against that mirror without a network call, so e-mails
(``app.tasks.gmail``) and the work history are matched locally and never leave the box; a
career employer the feed does not know becomes a local-only company (``local_company``).
A manually entered job's company is resolved by the scraper (``POST /v1/companies/resolve``)
and then mirrored.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from careervault_jobparse.text.company import normalize_company_name, similarity
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.scraper.models import CompanyRef, FeedCompany
from app.models import Company, CompanyAlias, ScrapeSource, WorkHistoryEntry

__all__ = [
    "find_company",
    "local_company",
    "mirror_company",
    "mirror_company_ref",
    "normalize_company_name",
    "resolve_career_companies",
    "similarity",
]

FUZZY_THRESHOLD = 0.85
"""Minimum ``similarity`` (0-1) for a fuzzy match to be accepted (the scraper's value)."""

FUZZY_MIN_LENGTH = 4
"""Normalised names shorter than this are never fuzzy matched; they must match exactly."""


def _find_fuzzy(session: Session, normalized: str, threshold: float) -> tuple[int, float] | None:
    """``(company_id, score)`` of the closest canonical name or alias at or above
    ``threshold``, or ``None``."""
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


def find_company(session: Session, raw_name: str, *, threshold: float = FUZZY_THRESHOLD) -> Company | None:
    """The mirrored ``Company`` that ``raw_name`` refers to (known alias, exact name, then
    closest fuzzy match), or ``None``. Read-only."""
    normalized = normalize_company_name(raw_name or "")
    if not normalized:
        return None
    alias = session.scalar(select(CompanyAlias).where(CompanyAlias.normalized_alias == normalized))
    if alias is not None:
        return alias.company
    company = session.scalar(select(Company).where(Company.normalized_name == normalized))
    if company is not None:
        return company
    fuzzy = _find_fuzzy(session, normalized, threshold)
    return session.get(Company, fuzzy[0]) if fuzzy is not None else None


def _adopt(session: Session, feed_id: int, name: str, normalized: str) -> Company:
    """The mirror row of the feed's company ``feed_id``: found by ``feed_id``, else the
    local row with the same normalised name (re-linked), else a new row. Flushed."""
    company = session.scalar(select(Company).where(Company.feed_id == feed_id))
    if company is None:
        company = session.scalar(select(Company).where(Company.normalized_name == normalized))
        if company is None:
            company = Company(name=name, normalized_name=normalized)
            session.add(company)
        company.feed_id = feed_id
    session.flush()
    return company


def mirror_company_ref(session: Session, ref: CompanyRef) -> Company:
    """The mirror row of ``ref`` (``{id, name}`` from ``/v1/companies/resolve``)."""
    return _adopt(session, ref.id, ref.name, normalize_company_name(ref.name))


def mirror_company(session: Session, feed: FeedCompany, sources: dict[str, ScrapeSource] | None = None) -> Company:
    """Upsert ``feed`` and its aliases into the mirror (flushed, not committed). ``notes``
    and ``tag`` of an existing row are kept. ``sources`` maps source keys to rows for the
    aliases' ``source``."""
    company = _adopt(session, feed.id, feed.name, feed.normalized_name)
    company.name = feed.name
    taken = session.scalar(
        select(Company.id).where(Company.normalized_name == feed.normalized_name, Company.id != company.id)
    )
    if taken is None:
        company.normalized_name = feed.normalized_name

    known = {a.normalized_alias: a for a in company.aliases}
    for alias in feed.aliases:
        row = known.get(alias.normalized_alias)
        if row is None:
            # A spelling that moved from another company (a later merge on the scraper side).
            row = session.scalar(select(CompanyAlias).where(CompanyAlias.normalized_alias == alias.normalized_alias))
            if row is None:
                row = CompanyAlias(normalized_alias=alias.normalized_alias)
                session.add(row)
            row.company = company
        row.alias = alias.alias
        row.match_kind = alias.match_kind
        row.similarity = alias.similarity
        row.source = (sources or {}).get(alias.source) if alias.source else None
    session.flush()
    return company


class CareerEntry(Protocol):
    """What ``resolve_career_companies`` reads of a work history entry: a ``WorkHistoryEntry``
    or a row selecting just these columns."""

    @property
    def id(self) -> int: ...
    @property
    def kind(self) -> str: ...
    @property
    def employer(self) -> str: ...


def local_company(session: Session, raw_name: str) -> Company | None:
    """``find_company``, else a new local-only company (``feed_id`` ``None``) with the name as
    its first alias; flushed. Used when a name must become a company without asking the
    scraper (career employers stay private, or the scraper is unreachable). A later feed
    sync links the row once the feed names the same company (``_adopt``)."""
    company = find_company(session, raw_name)
    normalized = normalize_company_name(raw_name or "")
    if company is not None or not normalized:
        return company
    company = Company(name=raw_name.strip(), normalized_name=normalized)
    company.aliases.append(
        CompanyAlias(alias=raw_name.strip(), normalized_alias=normalized, match_kind=CompanyAlias.MATCH_NEW)
    )
    session.add(company)
    session.flush()
    return company


def resolve_career_companies(session: Session, entries: Iterable[CareerEntry]) -> dict[int, Company]:
    """``{entry_id: company}`` for the positions among ``entries``: the mirrored company the
    employer matches (``find_company``), else a new local-only one, so a past employer can be
    tagged like any other. Nothing is sent to the scraper. New companies are committed."""
    by_name: dict[str, Company | None] = {}
    matched: dict[int, Company] = {}
    added = False
    for entry in entries:
        if entry.kind != WorkHistoryEntry.KIND_JOB:
            continue
        key = normalize_company_name(entry.employer or "")
        if not key:
            continue
        if key not in by_name:
            known = find_company(session, entry.employer)
            by_name[key] = known or local_company(session, entry.employer)
            added = added or known is None
        if (company := by_name[key]) is not None:
            matched[entry.id] = company
    if added:
        session.commit()
    return matched
