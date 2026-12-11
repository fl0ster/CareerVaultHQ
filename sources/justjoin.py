"""justjoin.it scraper: every offer of the board (all categories and locations).

The listing is a Next.js app: each page embeds its offers (``PAGE_SIZE`` per page, newest
first) in the React Server Components payload; a page past the last one is a 404. Offer pages embed the
full offer object (skills, salaries, work mode, the HTML body) the same way.
"""

from __future__ import annotations

import httpx

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_blocks, join_fields, resolve_rsc_ref, rsc_object, rsc_payload

NAME = "JustJoin"
BASE_URL = "https://justjoin.it"
URL = f"{BASE_URL}/job-offers/all-locations"
DOMAINS = ("justjoin.it",)
PAGE_SIZE = 50
MAX_PAGES = 10
"""Listing pages read per run at most. Listings are newest first, so frequent runs keep up
with only the first pages."""
JOB_PAGE_DELAY = 0.1
"""Seconds between two offer-page fetches (the default 0.5 s mostly made runs wait)."""

ROLE_CATEGORY_ALIASES = {
    "ai": "data",
    "pm": "management",
    "admin": "infrastructure",
    "net": "engineering",
    "c": "engineering",
    "go": "engineering",
    "scala": "engineering",
    "ruby": "engineering",
    "html": "engineering",
    "low-code": "engineering",
}
"""Category keys the keyword rules miss; erp, crm, game and other are left to the title."""

_PERIODS = {"hour": "hour", "day": "day", "week": "week", "month": "month", "year": "year"}
_WORK_MODES = {"remote": "remote", "hybrid": "hybrid", "office": "office"}


def parse_jobs(html: str) -> list[dict]:
    """Job links of one listing page (the ``{"offers":[...]}`` object of its RSC payload)."""
    offers = rsc_object(rsc_payload(html), '{"offers":[').get("offers") or []
    return [{"link": f"{BASE_URL}/job-offer/{o['slug']}"} for o in offers if isinstance(o, dict) and o.get("slug")]


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for page in range(1, MAX_PAGES + 1):
            resp = client.get(URL, params={"page": page} if page > 1 else None)
            if resp.status_code == 404:
                break  # past the last page
            resp.raise_for_status()
            page_jobs = parse_jobs(resp.text)
            for job in page_jobs:
                if job["link"] not in seen:
                    seen.add(job["link"])
                    jobs.append(job)
            if len(page_jobs) < PAGE_SIZE:
                break
    return jobs


def _offer(html: str) -> tuple[dict, str]:
    """The offer object embedded in an offer page, plus the decoded RSC payload."""
    payload = rsc_payload(html)
    return rsc_object(payload, '{"offer":{"slug":').get("offer") or {}, payload


def _label(value) -> str:
    return (value.get("label") or value.get("value") or "") if isinstance(value, dict) else (value or "")


def _original_salaries(offer: dict) -> list[dict]:
    """Employment types as the employer stated them (justjoin adds copies converted to
    other currencies)."""
    return [
        et for et in offer.get("employmentTypes") or [] if isinstance(et, dict) and et.get("currencySource") != "conversion"
    ]


def _contracts(offer: dict) -> list[str]:
    out = []
    for et in _original_salaries(offer):
        name = _label(et.get("label")) or et.get("type") or ""
        lo, hi = et.get("from"), et.get("to")
        if lo or hi:
            gross = "gross" if et.get("gross") else "net"
            out.append(f"{name} ({lo}-{hi} {et.get('currency') or ''} {gross} / {et.get('unit') or ''})")
        elif name:
            out.append(name)
    return out


def _skills(items: list | None) -> list[str]:
    out = []
    for s in items or []:
        name = s.get("name") if isinstance(s, dict) else s
        level = s.get("level") if isinstance(s, dict) else None
        if name:
            out.append(f"{name} ({level}/5)" if level else name)
    return out


def parse_title(html: str) -> str:
    """Job title of an offer page (``offer.title``)."""
    return (_offer(html)[0].get("title") or "").strip()


def parse_company(html: str) -> str:
    """Hiring company of an offer page (``offer.companyName``)."""
    return (_offer(html)[0].get("companyName") or "").strip()


def parse_description(html: str) -> str:
    """Structured offer data plus the HTML body (an RSC text row) of an offer page."""
    offer, payload = _offer(html)
    if not offer:
        return ""
    return join_fields(
        [
            ("Title", offer.get("title")),
            ("Company", offer.get("companyName")),
            ("Level", _label(offer.get("experienceLevel"))),
            ("Work Mode", _label(offer.get("workplaceType"))),
            ("Working Time", _label(offer.get("workingTime"))),
            ("Location", [p for p in (offer.get("city"), offer.get("street")) if p and p != "-"]),
            ("Employment", _contracts(offer)),
            ("Required Skills", _skills(offer.get("requiredSkills"))),
            ("Nice To Have Skills", _skills(offer.get("niceToHaveSkills"))),
            ("Description:", html_to_blocks(resolve_rsc_ref(payload, offer.get("body")))),
        ]
    )


def parse_salary(html: str) -> dict | None:
    """The first stated salary of an offer page's employment types (in the employer's
    currency); ``None`` when the offer states none."""
    for et in _original_salaries(_offer(html)[0]):
        lo, hi = et.get("from"), et.get("to")
        if lo is None and hi is None:
            continue
        currency = str(et.get("currency") or "").upper() or None
        gross = et.get("gross") if isinstance(et.get("gross"), bool) else None
        unit = str(et.get("unit") or "").lower()
        return {
            "min": float(lo) if lo is not None else None,
            "max": float(hi) if hi is not None else None,
            "currency": currency,
            "period": _PERIODS.get(unit),
            "gross": gross,
            "raw": " ".join(
                filter(
                    None,
                    [f"{lo or ''}-{hi or ''}", currency, {True: "gross", False: "net"}.get(gross), unit and f"/ {unit}"],
                )
            ),
        }
    return None


def parse_work_mode(html: str) -> str | None:
    """Work mode of an offer page (``offer.workplaceType``: remote / hybrid / office)."""
    value = _label(_offer(html)[0].get("workplaceType"))
    return _WORK_MODES.get(str(value).lower())


def parse_board_category(html: str) -> str:
    """justjoin.it's own category of an offer page (``offer.category.key``, e.g. ``"data"``,
    ``"pm"``); ``""`` when it has none. Translated by ``role_category_for``."""
    category = _offer(html)[0].get("category")
    return str((category.get("key") if isinstance(category, dict) else category) or "").strip()
