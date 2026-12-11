"""it.pracuj.pl scraper: every IT offer of pracuj.pl (all IT specialisations, any work mode).

Pracuj Group board, like theprotocol.it: listing and offer pages are Next.js apps whose
``__NEXT_DATA__`` carries react-query state (``dehydratedState.queries``). The listing
(newest first) groups offers published in several cities (50 groups per page, ``?pn=<n>``);
offer pages carry the offer with its section model.
"""

from __future__ import annotations

import httpx
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import join_fields, next_data_props, parse_pracuj_sections

NAME = "PracujIT"
URL = "https://it.pracuj.pl/praca"
"""Listing scraped: pracuj.pl's IT section only. Add filters as query parameters to narrow
it (``wm=home-office`` fully remote, ``its=backend,devops`` IT specialisations)."""
DOMAINS = ("pracuj.pl",)
PAGE_SIZE = 50
MAX_PAGES = 10
"""Listing pages read per run at most. Listings are newest first, so frequent runs keep up
with only the first pages."""

_WORK_MODE_WORDS = {"home-office": "remote", "hybrid": "hybrid", "full-office": "onsite"}

ROLE_CATEGORY_ALIASES = {
    "Product Management": "management",
    "Project Management": "management",
    "Agile": "management",
    "Business analytics": "management",
    "System analytics": "management",
    "IT admin": "infrastructure",
}
"""IT specialisations the keyword rules miss or misread ("IT admin" would be engineering,
the analytics ones data); "SAP&ERP" is left to the title."""
_BROAD_SPECIALIZATIONS = {"Architecture"}
"""Specialisations employers tick next to the real one; used only when there is no other."""


def _queries(html: str) -> list[dict]:
    """``state.data`` of every react-query query embedded in a page."""
    queries = (next_data_props(html).get("dehydratedState") or {}).get("queries") or []
    states = [((q or {}).get("state") or {}).get("data") for q in queries]
    return [s for s in states if isinstance(s, dict)]


def parse_jobs(html: str) -> tuple[list[dict], int | None]:
    """``(job links, total grouped offer count)`` of one listing page: one link per group
    (the group's first offer)."""
    state = next((s for s in _queries(html) if "groupedOffers" in s), {})
    jobs = []
    for group in state.get("groupedOffers") or []:
        offers = (group or {}).get("offers") or []
        link = offers[0].get("offerAbsoluteUri") if offers and isinstance(offers[0], dict) else None
        if link:
            jobs.append({"link": link})
    return jobs, state.get("groupedOffersTotalCount")


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers=HEADERS, timeout=60, follow_redirects=True) as client:
        for page in range(1, MAX_PAGES + 1):
            resp = client.get(URL, params={"pn": page} if page > 1 else None)
            resp.raise_for_status()
            page_jobs, total = parse_jobs(resp.text)
            for job in page_jobs:
                if job["link"] not in seen:
                    seen.add(job["link"])
                    jobs.append(job)
            if not page_jobs or (total is not None and page * PAGE_SIZE >= total):
                break
    return jobs


def _offer(html: str) -> dict:
    """The job offer query of an offer page."""
    return next((s for s in _queries(html) if "sections" in s and "attributes" in s), {})


def _employment(offer: dict) -> dict:
    return (offer.get("attributes") or {}).get("employment") or {}


def _text(value) -> str:
    """A pracuj.pl label: a plain string or ``{"name"|"text"|"code": ...}``."""
    if isinstance(value, dict):
        return str(value.get("name") or value.get("text") or value.get("code") or "")
    return str(value or "")


def _names(items) -> list[str]:
    out = []
    for i in items or []:
        name = (i.get("name") or i.get("text") or _text(i.get("label"))) if isinstance(i, dict) else str(i)
        if name:
            out.append(name)
    return out


def _salary_text(contract: dict) -> str:
    """``"220-250 PLN net (+ VAT) / hourly"`` of a contract type; ``""`` without one."""
    sal = contract.get("salary") or {}
    if sal.get("from") is None and sal.get("to") is None:
        return ""
    currency = sal.get("currency")
    currency = (
        (currency.get("code") or currency.get("symbol"))
        if isinstance(currency, dict)
        else currency or sal.get("currencyCode")
    )
    unit = sal.get("timeUnit") or {}
    unit = _text(unit.get("longForm") or unit.get("shortForm")) if isinstance(unit, dict) else _text(unit)
    amount = "-".join(str(v) for v in (sal.get("from"), sal.get("to")) if v is not None)
    kind = _text(sal.get("salaryKind")) or _text(sal.get("kindCode"))
    return " ".join(str(p) for p in (amount, currency, kind, f"/ {unit}") if p).strip(" /")


def parse_title(html: str) -> str:
    """Job title of an offer page."""
    return ((_offer(html).get("attributes") or {}).get("jobTitle") or "").strip()


def parse_company(html: str) -> str:
    """Hiring company of an offer page."""
    return ((_offer(html).get("attributes") or {}).get("displayEmployerName") or "").strip()


def parse_description(html: str) -> str:
    """Structured offer data plus its attributes (specialisations, technologies,
    languages, ...) and sections."""
    offer = _offer(html)
    if not offer:
        return ""
    attrs = offer.get("attributes") or {}
    employment = _employment(offer)
    contracts = []
    for c in employment.get("typesOfContracts") or []:
        sal = _salary_text(c)
        contracts.append(f"{c.get('name')} ({sal})" if sal else c.get("name") or "")
    # Primary / secondary attributes reuse the section renderer, each wrapped as a section.
    attr_sections = [
        {"title": _text(a.get("label")) or a.get("code"), "model": a.get("model")}
        for a in (offer.get("primaryAttributes") or []) + (offer.get("secondaryAttributes") or [])
        if isinstance(a, dict) and a.get("model")
    ]
    return join_fields(
        [
            ("Title", attrs.get("jobTitle")),
            ("Employer", attrs.get("displayEmployerName")),
            ("Categories", _names(attrs.get("categories"))),
            ("Location", [w.get("displayAddress") for w in attrs.get("workplaces") or [] if w.get("displayAddress")]),
            ("Fully Remote", "yes" if employment.get("entirelyRemoteWork") else ""),
            ("Work Modes", _names(employment.get("workModes"))),
            ("Position Levels", _names(employment.get("positionLevels"))),
            ("Work Schedules", _names(employment.get("workSchedules"))),
            ("Contracts", [c for c in contracts if c]),
            ("Published", str((offer.get("publicationDetails") or {}).get("lastPublishedUtc") or "")[:10]),
            ("Archived", "yes" if attrs.get("isArchive") or attrs.get("isWithdrawn") else ""),
            ("", parse_pracuj_sections(attr_sections)),
            ("", parse_pracuj_sections(offer.get("sections"))),
        ]
    )


def parse_salary(html: str) -> dict | None:
    """The salary of the offer's first contract type that states one; ``None`` without."""
    for contract in _employment(_offer(html)).get("typesOfContracts") or []:
        sal = contract.get("salary") or {}
        text = _salary_text(contract)
        salary = salary_from_text(text, default_currency="PLN") if text else None
        if salary:
            lo, hi = sal.get("from"), sal.get("to")
            salary["min"] = float(lo) if lo is not None else None
            salary["max"] = float(hi) if hi is not None else None
            return salary
    return None


def parse_work_mode(html: str) -> str | None:
    """Work mode of an offer page: ``remote`` when it can be done entirely remotely
    (``entirelyRemoteWork``, even if office / hybrid work is offered too), else its
    ``workModes`` codes (``home-office``, ``hybrid``, ``full-office``; several of them make
    it hybrid)."""
    employment = _employment(_offer(html))
    if employment.get("entirelyRemoteWork"):
        return "remote"
    codes = [str(m.get("code") or "") for m in employment.get("workModes") or [] if isinstance(m, dict)]
    return work_mode_from_text(" ".join(_WORK_MODE_WORDS.get(c, c) for c in codes))


def parse_board_category(html: str) -> str:
    """pracuj.pl's own category of an offer page: its IT specialisation (the
    ``it-specializations`` attribute, e.g. ``"Backend"``, ``"QA/Testing"``; listed
    alphabetically, so the first one that is not ``"Architecture"``), else its first category
    (``"Programowanie"``); ``""`` without either. Translated by ``role_category_for``."""
    offer = _offer(html)
    specs = []
    for attr in (offer.get("primaryAttributes") or []) + (offer.get("secondaryAttributes") or []):
        if isinstance(attr, dict) and attr.get("code") == "it-specializations":
            specs = [n.strip() for n in _names((attr.get("model") or {}).get("items")) if n.strip()]
            break
    if specs:
        return next((s for s in specs if s not in _BROAD_SPECIALIZATIONS), specs[0])
    categories = (offer.get("attributes") or {}).get("categories") or []
    first = categories[0] if categories and isinstance(categories[0], dict) else {}
    name = first.get("name")
    return name.strip() if isinstance(name, str) else ""
