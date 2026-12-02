"""Bulldogjob scraper: remote fullstack / mobile / backend / gamedev offers (the filters are
part of ``URL``).

Listing and offer pages are Next.js apps embedding their data in ``__NEXT_DATA__``: the
listing 50 offers per page plus the total count, offer pages the full job object.
"""

from __future__ import annotations

import json
from functools import lru_cache

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_scraper.fetch import HEADERS
from careervault_scraper.sources._helpers import html_to_text, join_fields

NAME = "BulldogJob"
BASE_URL = "https://bulldogjob.pl"
URL = f"{BASE_URL}/companies/jobs/s/city,Remote/role,fullstack,mobile,backend,gamedev"
"""Listing scraped; edit its ``city,...`` / ``role,...`` segments to change the scope."""
DOMAINS = ("bulldogjob.pl", "bulldogjob.com")
MAX_PAGES = 20
"""Pages are fetched until the total count is reached; the cap guards against loops."""

_CONTRACTS = (
    ("contractB2b", "B2B", "b2bSalary"),
    ("contractEmployment", "Employment contract", "employmentSalary"),
    ("contractOther", "Other", "otherSalary"),
)
_PERIODS = {"hour": "hour", "day": "day", "week": "week", "month": "month", "year": "year"}
_WORK_MODE_WORDS = {
    "full-remote": "remote",
    "remote": "remote",
    "hybrid": "hybrid",
    "office": "onsite",
    "stationary": "onsite",
}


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
    """``(job links, total offer count)`` of one listing page."""
    props = _next_data(html)
    jobs = [{"link": f"{BASE_URL}/companies/jobs/{o['id']}"} for o in props.get("jobs") or [] if o.get("id")]
    return jobs, props.get("totalCount") or 0


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for page in range(1, MAX_PAGES + 1):
            resp = client.get(URL if page == 1 else f"{URL}/page,{page}")
            resp.raise_for_status()
            page_jobs, total = parse_jobs(resp.text)
            new = [job for job in page_jobs if job["link"] not in seen]
            seen.update(job["link"] for job in new)
            jobs.extend(new)
            if not new or len(seen) >= total:
                break
    return jobs


def _job(html: str) -> dict:
    """The job object of an offer page."""
    return (_next_data(html).get("data") or {}).get("job") or {}


def _salary_text(s: dict | None) -> str:
    if not s or s.get("hidden"):
        return ""
    amount = s.get("money")
    if not amount and (s.get("minValue") or s.get("maxValue")):
        amount = f"{s.get('minValue') or ''}-{s.get('maxValue') or ''}".strip("-")
    return f"{amount} {s.get('currency') or ''} / {s.get('timeframe') or ''}".strip(" /") if amount else ""


def parse_title(html: str) -> str:
    """Job title of an offer page (``job.position``)."""
    return (_job(html).get("position") or "").strip()


def parse_company(html: str) -> str:
    """Hiring company of an offer page."""
    return ((_job(html).get("company") or {}).get("name") or "").strip()


def parse_description(html: str) -> str:
    """Structured job data plus its description, requirements, offer and recruitment
    process sections."""
    job = _job(html)
    if not job:
        return ""
    contracts = []
    for flag, name, key in _CONTRACTS:
        if job.get(flag):
            sal = _salary_text(job.get(key))
            contracts.append(f"{name} ({sal})" if sal else name)
    cities = []
    for loc in job.get("locations") or []:
        place = (loc or {}).get("location") or {}
        city = place.get("cityEn") or place.get("cityPl")
        if city and city not in cities:
            cities.append(city)
    benefits = [(b.get("name") or b.get("text")) if isinstance(b, dict) else str(b) for b in job.get("benefits") or []]
    return join_fields(
        [
            ("Title", job.get("position")),
            ("Company", (job.get("company") or {}).get("name")),
            ("Level", job.get("experienceLevel")),
            ("Minimum Experience", f"{job['minExperienceInYears']} years" if job.get("minExperienceInYears") else ""),
            ("Work Mode", job.get("workModes") or ("remote" if job.get("remote") else "")),
            ("Work From", job.get("workFrom")),
            ("Location", cities),
            ("Working Time", job.get("employmentType")),
            ("Employment", contracts),
            ("Main Technology", job.get("mainTechnology")),
            ("Technologies", job.get("technologyTags")),
            ("Description:", html_to_text(job.get("details"))),
            ("Requirements:", html_to_text(job.get("requirements"))),
            ("We Offer:", html_to_text(job.get("offer"))),
            ("Recruitment Process:", html_to_text(job.get("recruitmentProcess"))),
            ("Benefits", [b for b in benefits if b]),
        ]
    )


def parse_salary(html: str) -> dict | None:
    """The salary of the offer's first contract type that shows one (``"26 000 - 32 000"``
    PLN / month); ``None`` when every salary is hidden."""
    job = _job(html)
    for flag, _name, key in _CONTRACTS:
        s = job.get(key)
        text = _salary_text(s) if job.get(flag) else ""
        salary = salary_from_text(text, default_currency=s.get("currency")) if text else None
        if salary:
            salary["period"] = _PERIODS.get(str(s.get("timeframe") or "").lower()) or salary["period"]
            return salary
    return None


def parse_work_mode(html: str) -> str | None:
    """Work mode of an offer page (``job.workModes``, e.g. ``["full-remote"]``; else the
    ``remote`` flag)."""
    job = _job(html)
    modes = job.get("workModes") or []
    if modes:
        return work_mode_from_text(" ".join(_WORK_MODE_WORDS.get(str(m).lower(), str(m)) for m in modes))
    return "remote" if job.get("remote") else None
