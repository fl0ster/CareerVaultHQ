"""Companies by deterministic id.

A company's id is ``pica_jobparse.text.company.company_key`` of its name: normalised
(case, accents, punctuation) with a trailing legal form dropped, e.g. ``"cd-projekt-red"``.
The scraper uses the same function, so a posting's ``company.id`` from any job feed (bundled
or managed) is the app's ``Company.id`` as is, and names seen locally (manual jobs, the work
history, e-mails) land on the same rows without asking the scraper. Spellings that differ
beyond that (typos, abbreviations) are different companies.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol

from pica_jobparse.text.company import company_key, normalize_company_name, similarity
from sqlalchemy import ColumnElement, Row, case, func, or_, select
from sqlalchemy.orm import Session

from app.integrations.scraper.models import CompanyRef
from app.models import Application, Company, JobParseResult, WorkHistoryEntry

__all__ = [
    "company_for",
    "company_key",
    "find_company",
    "company_by_id",
    "normalize_company_name",
    "resolve_career_companies",
    "similarity",
    "suggest_companies",
    "upsert_feed_company",
]


def company_by_id(session: Session, key: str) -> Company | None:
    """The current tenant's company ``key`` (its primary key also holds the tenant)."""
    return session.scalar(select(Company).where(Company.id == key))


def find_company(session: Session, raw_name: str | None) -> Company | None:
    """The known company named ``raw_name`` (same key), or ``None``. Read-only."""
    key = company_key(raw_name)
    return company_by_id(session, key) if key is not None else None


def _get_or_create(session: Session, key: str, name: str) -> Company:
    company = company_by_id(session, key)
    if company is None:
        company = Company(id=key, name=name.strip() or key)
        session.add(company)
        session.flush()
    return company


def company_for(session: Session, raw_name: str | None) -> Company | None:
    """The company named ``raw_name``, created with that spelling as its name on first
    sight (flushed, not committed). ``None`` for an empty name."""
    key = company_key(raw_name)
    return _get_or_create(session, key, raw_name or "") if key is not None else None


def upsert_feed_company(session: Session, ref: CompanyRef) -> Company:
    """The company of a feed posting (``{id, name}`` from the scraper), created if new."""
    return _get_or_create(session, ref.id, ref.name)


class CareerEntry(Protocol):
    """What ``resolve_career_companies`` reads of a work history entry: a ``WorkHistoryEntry``
    or a row selecting just these columns."""

    @property
    def id(self) -> int: ...
    @property
    def kind(self) -> str: ...
    @property
    def employer(self) -> str: ...


def resolve_career_companies(session: Session, entries: Iterable[CareerEntry]) -> dict[int, Company]:
    """``{entry_id: company}`` for the positions among ``entries`` (``company_for`` of the
    employer), so a past employer can be tagged like any other company. Nothing is sent to the
    scraper. New companies are committed."""
    matched: dict[int, Company] = {}
    created = False
    for entry in entries:
        if entry.kind != WorkHistoryEntry.KIND_JOB:
            continue
        key = company_key(entry.employer)
        if key is None:
            continue
        created = created or company_by_id(session, key) is None
        matched[entry.id] = _get_or_create(session, key, entry.employer)
    if created:
        session.commit()
    return matched


def _dealt_with(session: Session) -> ColumnElement[bool]:
    """The user tagged the company, has an application to it or worked there."""
    applied_to = (
        select(JobParseResult.company_id)
        .join(Application, Application.job_parse_result_id == JobParseResult.id)
        .where(JobParseResult.company_id.is_not(None))
    )
    # Positions hold the employer's name only, and its key can't be computed in SQL.
    employers = session.scalars(
        select(WorkHistoryEntry.employer).where(WorkHistoryEntry.kind == WorkHistoryEntry.KIND_JOB).distinct()
    )
    worked_at = {key for employer in employers if (key := company_key(employer)) is not None}
    return or_(Company.tag.is_not(None), Company.id.in_(applied_to), Company.id.in_(worked_at))


def suggest_companies(session: Session, text: str, limit: int) -> Sequence[Row[tuple[str, str, str | None, bool]]]:
    """``(id, name, tag, exact)`` of up to ``limit`` companies whose name contains ``text`` (any
    case, accents and punctuation), the closest matches first: the company ``text`` names
    (``exact``), then names starting with it, then names with a word starting with it. Among
    equals, and without ``text``, the companies the user dealt with come first, then by name.
    Read-only."""
    text = text.strip()
    key = company_key(text)
    query = select(Company.id, Company.name, Company.tag, (Company.id == key).label("exact"))
    order: list[ColumnElement] = []
    if text:
        matches = [func.lower(Company.name).contains(text.lower(), autoescape=True)]
        if key is not None:
            matches.append(Company.id.contains(key, autoescape=True))
            closeness = case(
                (Company.id == key, 0),
                (Company.id.startswith(key, autoescape=True), 1),
                (Company.id.contains(f"-{key}", autoescape=True), 2),
                else_=3,
            )
            order.append(closeness)
        query = query.where(or_(*matches))
    order += [case((_dealt_with(session), 0), else_=1), func.lower(Company.name), Company.id]
    return session.execute(query.order_by(*order).limit(limit)).all()
