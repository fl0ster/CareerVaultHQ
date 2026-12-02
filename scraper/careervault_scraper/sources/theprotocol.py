"""theprotocol.it scraper: remote B2B mobile offers (the filters are part of ``URL``).

theprotocol.it is a Pracuj Group board: listing and offer pages are Next.js apps embedding
their data in ``__NEXT_DATA__`` (the listing 50 offers per page, ``?pageNumber=<n>``;
offer pages the offer with the section model shared with pracuj.pl).
"""

from __future__ import annotations

import json
from functools import lru_cache

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_scraper.fetch import HEADERS
from careervault_scraper.sources._helpers import join_fields, parse_pracuj_sections

NAME = "TheProtocol"
BASE_URL = "https://theprotocol.it"
URL = f"{BASE_URL}/filtry/mobile;sp/kontrakt-b2b;c/zdalna;rw?sessionChange=false"
"""Listing scraped; edit its ``<value>;<filter>`` path segments to change the scope
(``sp`` specialisation, ``c`` contract, ``rw`` work mode)."""
DOMAINS = ("theprotocol.it",)
MAX_PAGES = 20

_WORK_MODE_WORDS = {"home-office": "remote", "hybrid": "hybrid", "full-office": "onsite"}


@lru_cache(maxsize=8)  # parsed once per page, not once per field
def _next_data(html: str) -> dict:
    script = BeautifulSoup(html, "html.parser").find("script", id="__NEXT_DATA__")
    if not script:
        return {}
    try:
        data = json.loads(script.string or "")
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return (data.get("props") or {}).get("pageProps") or {}


def parse_jobs(html: str) -> tuple[list[dict], int]:
    """``(job links, page count)`` of one listing page."""
    response = _next_data(html).get("offersResponse") or {}
    jobs = [
        {"link": f"{BASE_URL}/szczegoly/praca/{o['offerUrlName']}"}
        for o in response.get("offers") or []
        if isinstance(o, dict) and o.get("offerUrlName")
    ]
    return jobs, (response.get("page") or {}).get("count") or 1


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for page in range(1, MAX_PAGES + 1):
            resp = client.get(URL if page == 1 else f"{URL}{'&' if '?' in URL else '?'}pageNumber={page}")
            resp.raise_for_status()
            page_jobs, pages = parse_jobs(resp.text)
            for job in page_jobs:
                if job["link"] not in seen:
                    seen.add(job["link"])
                    jobs.append(job)
            if not page_jobs or page >= pages:
                break
    return jobs


def _offer(html: str) -> dict:
    """The offer object of an offer page."""
    offer = _next_data(html).get("offer")
    return offer if isinstance(offer, dict) else {}


def _employment(offer: dict) -> dict:
    return (offer.get("attributes") or {}).get("employment") or {}


def _salary_text(contract: dict) -> str:
    """``"130-180 zł netto (+ VAT) / godzinowo"`` of a contract type; ``""`` without one."""
    sal = contract.get("salary") or {}
    if sal.get("from") is None and sal.get("to") is None:
        return ""
    unit = sal.get("timeUnit") or {}
    amount = "-".join(str(v) for v in (sal.get("from"), sal.get("to")) if v is not None)
    parts = [
        amount,
        sal.get("currencyCode"),
        sal.get("kindCode"),
        f"/ {unit.get('longForm') or unit.get('shortForm') or ''}",
    ]
    return " ".join(str(p) for p in parts if p).strip(" /")


def parse_title(html: str) -> str:
    """Job title of an offer page."""
    return (((_offer(html).get("attributes") or {}).get("title") or {}).get("value") or "").strip()


def parse_company(html: str) -> str:
    """Hiring company of an offer page."""
    return (((_offer(html).get("attributes") or {}).get("employer") or {}).get("name") or "").strip()


def parse_description(html: str) -> str:
    """Structured offer data plus its sections (``jsonSections``)."""
    offer = _offer(html)
    if not offer:
        return ""
    attrs = offer.get("attributes") or {}
    employment = _employment(offer)
    contracts = []
    for c in employment.get("typesOfContracts") or []:
        sal = _salary_text(c)
        contracts.append(f"{c.get('name')} ({sal})" if sal else c.get("name"))
    techs = offer.get("technologies") or {}
    return join_fields(
        [
            ("Title", (attrs.get("title") or {}).get("value")),
            ("Employer", (attrs.get("employer") or {}).get("name")),
            ("Work Mode", [m.get("name") for m in employment.get("detailedWorkModes") or [] if m.get("name")]),
            ("Level", employment.get("positionLevelIds")),
            ("Employment", [c for c in contracts if c]),
            ("Expected Technologies", [t.get("name") for t in techs.get("expected") or [] if t.get("name")]),
            ("Optional Technologies", [t.get("name") for t in techs.get("optional") or [] if t.get("name")]),
            ("", parse_pracuj_sections(offer.get("jsonSections"))),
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
    """Work mode of an offer page (``detailedWorkModes`` codes: ``home-office``, ``hybrid``,
    ``full-office``; several of them make it hybrid)."""
    modes = _employment(_offer(html)).get("detailedWorkModes") or []
    codes = [str(m.get("code") or "") for m in modes if isinstance(m, dict)]
    return work_mode_from_text(" ".join(_WORK_MODE_WORDS.get(c, c) for c in codes))
