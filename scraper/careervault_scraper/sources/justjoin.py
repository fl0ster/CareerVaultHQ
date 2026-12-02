"""justjoin.it scraper: offers of the categories in ``CATEGORIES`` (mobile and game development).

The listing is a Next.js app: each page embeds its offers (``PAGE_SIZE`` per page) in the
React Server Components payload; a page past the last one is a 404. Offer pages embed the
full offer object (skills, salaries, work mode, the HTML body) the same way.
"""

from __future__ import annotations

from functools import lru_cache

import httpx

from careervault_scraper.fetch import HEADERS
from careervault_scraper.sources._helpers import decode_rsc, html_to_blocks, join_fields, resolve_rsc_ref, rsc_object

NAME = "JustJoin"
BASE_URL = "https://justjoin.it"
CATEGORIES = ("mobile", "game")
"""Listing categories scraped (``/job-offers/all-locations/<category>``)."""
URL = f"{BASE_URL}/job-offers/all-locations/{CATEGORIES[0]}"
DOMAINS = ("justjoin.it",)
PAGE_SIZE = 50
MAX_PAGES = 20
"""Per category; only guards against an endless loop."""

_PERIODS = {"hour": "hour", "day": "day", "week": "week", "month": "month", "year": "year"}
_WORK_MODES = {"remote": "remote", "hybrid": "hybrid", "office": "office"}


def parse_jobs(html: str) -> list[dict]:
    """Job links of one listing page (the ``{"offers":[...]}`` object of its RSC payload)."""
    offers = rsc_object(decode_rsc(html), '{"offers":[').get("offers") or []
    return [{"link": f"{BASE_URL}/job-offer/{o['slug']}"} for o in offers if isinstance(o, dict) and o.get("slug")]


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for category in CATEGORIES:
            listing_url = f"{BASE_URL}/job-offers/all-locations/{category}"
            for page in range(1, MAX_PAGES + 1):
                resp = client.get(listing_url, params={"page": page} if page > 1 else None)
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


@lru_cache(maxsize=8)  # parsed once per page, not once per field
def _offer(html: str) -> tuple[dict, str]:
    """The offer object embedded in an offer page, plus the decoded RSC payload."""
    payload = decode_rsc(html)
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
