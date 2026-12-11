"""NoFluffJobs scraper: every IT posting of the board (the categories in ``CATEGORIES``, Poland).

The listing comes from the public search API (``POST /api/search/posting``), newest first,
paged with a ``page`` query parameter. Posting pages are an Angular app that embeds the full posting
(salary, requirements, tasks, description) in its ``serverApp-state`` script.
"""

from __future__ import annotations

import httpx

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_text, join_fields, script_json

NAME = "NoFluffJobs"
BASE_URL = "https://nofluffjobs.com"
CATEGORIES = (
    "backend",
    "frontend",
    "fullstack",
    "mobile",
    "embedded",
    "gameDev",
    "architecture",
    "testing",
    "devops",
    "security",
    "sysAdministrator",
    "support",
    "data",
    "artificialIntelligence",
    "businessIntelligence",
    "businessAnalyst",
    "projectManager",
    "productManagement",
    "agile",
    "ux",
    "erp",
)
"""Search categories scraped (``criteriaSearch.category``): the board's IT ones. Left out:
sales, marketing, officeAdministration, hr, finance, customerService, law, logistics,
consulting, civilEngineer, mechanics, electricalEng, electronics, telecommunication,
automation, robotics and other."""
URL = f"{BASE_URL}/pl/?criteria=category%3D{','.join(CATEGORIES)}"
API_URL = f"{BASE_URL}/api/search/posting"
API_PARAMS = {"salaryCurrency": "PLN", "salaryPeriod": "month", "region": "pl"}
DOMAINS = ("nofluffjobs.com",)
MAX_PAGES = 10
"""Listing pages read per run at most (~150 postings each). Listings are newest first, so
frequent runs keep up with only the first pages."""
JOB_PAGE_DELAY = 0.1
"""Seconds between two posting-page fetches. A page loads in ~0.15 s; the default 0.5 s
pause made a run take most of its time waiting."""

ROLE_CATEGORY_ALIASES = {
    "artificialIntelligence": "data",
    "businessIntelligence": "data",
    "businessAnalyst": "management",
    "productManagement": "management",
    "agile": "management",
}
"""Category keys the keyword rules miss (camelCase); gameDev and erp are left to the title."""

_PERIODS = {"hour": "hour", "day": "day", "week": "week", "month": "month", "year": "year"}
_GROSS = {"permanent": True, "b2b": False}
"""NoFluffJobs states employment-contract salaries gross and B2B ones net (+VAT)."""


def parse_jobs(data: dict) -> list[dict]:
    """Job links of one search API response."""
    return [
        {"link": f"{BASE_URL}/job/{p['url']}"}
        for p in data.get("postings") or []
        if isinstance(p, dict) and p.get("url") and p.get("title")
    ]


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    payload = {"criteriaSearch": {"category": list(CATEGORIES)}}
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for page in range(1, MAX_PAGES + 1):
            resp = client.post(API_URL, params={**API_PARAMS, "page": page}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            page_jobs = parse_jobs(data)
            for job in page_jobs:
                if job["link"] not in seen:
                    seen.add(job["link"])
                    jobs.append(job)
            if not page_jobs or page >= (data.get("totalPages") or 1):
                break
    return jobs


def _posting(html: str) -> dict:
    """The posting object of a posting page's Angular state (``/posting/<id>`` entry)."""
    state = script_json(html, "serverApp-state")
    if not isinstance(state, dict):
        return {}
    posting = next((v for k, v in state.items() if k.startswith("/posting/")), None)
    return posting if isinstance(posting, dict) else {}


def _salaries(posting: dict) -> tuple[dict, list[tuple[str, dict]]]:
    """``(salary block, [(contract type, {"period", "range"}), ...])`` of a posting."""
    ess = posting.get("essentials") or {}
    salary = ess.get("originalSalary") or ess.get("convertedSalary") or {}
    types = [(name, val) for name, val in (salary.get("types") or {}).items() if isinstance(val, dict)]
    return salary, types


def _location(posting: dict) -> list[str]:
    places = (posting.get("location") or {}).get("places") or []
    return list(dict.fromkeys(p["city"] for p in places if isinstance(p, dict) and p.get("city")))


def parse_title(html: str) -> str:
    """Job title of a posting page."""
    return (_posting(html).get("title") or "").strip()


def parse_company(html: str) -> str:
    """Hiring company of a posting page."""
    return ((_posting(html).get("company") or {}).get("name") or "").strip()


def parse_description(html: str) -> str:
    """Structured posting data plus its requirements, tasks and description."""
    p = _posting(html)
    if not p:
        return ""
    salary, types = _salaries(p)
    salaries = [
        f"{name}: {val['range'][0]}-{val['range'][-1]} {salary.get('currency') or ''} / {val.get('period') or ''}"
        for name, val in types
        if val.get("range")
    ]
    reqs = p.get("requirements") or {}
    benefits = p.get("benefits") or {}
    return join_fields(
        [
            ("Title", p.get("title")),
            ("Company", (p.get("company") or {}).get("name")),
            ("Seniority", (p.get("basics") or {}).get("seniority")),
            ("Location", _location(p)),
            ("Salary", salaries),
            ("Requirements (Must)", [m.get("value") for m in reqs.get("musts") or [] if m.get("value")]),
            ("Requirements (Nice)", [n.get("value") for n in reqs.get("nices") or [] if n.get("value")]),
            ("Requirements Description:", html_to_text(reqs.get("description"))),
            ("Daily Tasks:", "\n".join(f"- {t}" for t in (p.get("specs") or {}).get("dailyTasks") or [])),
            ("Description:", html_to_text((p.get("details") or {}).get("description"))),
            ("Benefits", benefits.get("benefits")),
            ("Office Perks", benefits.get("officePerks")),
        ]
    )


def parse_salary(html: str) -> dict | None:
    """The first contract type's salary range of a posting page (in the employer's
    currency); ``None`` when it states none."""
    salary, types = _salaries(_posting(html))
    for name, val in types:
        rng = [v for v in val.get("range") or [] if isinstance(v, int | float)]
        if not rng:
            continue
        currency = str(salary.get("currency") or "").upper() or None
        period = str(val.get("period") or "").lower()
        return {
            "min": float(rng[0]),
            "max": float(rng[-1]),
            "currency": currency,
            "period": _PERIODS.get(period),
            "gross": _GROSS.get(name),
            "raw": " ".join(filter(None, [f"{rng[0]}-{rng[-1]}", currency, period and f"/ {period}", f"({name})"])),
        }
    return None


def parse_work_mode(html: str) -> str | None:
    """Work mode of a posting page: ``remote`` when it lists a "Remote" place (or allows 5
    remote days a week), ``hybrid`` when it allows some remote days, ``office`` when it
    allows none; ``None`` when the posting does not say."""
    location = _posting(html).get("location") or {}
    if location.get("fullyRemote") or "Remote" in _location({"location": location}):
        return "remote"
    days = location.get("remote")
    if not isinstance(days, int) or isinstance(days, bool):
        return None
    if days >= 5:
        return "remote"
    return "hybrid" if days > 0 else "office"


def parse_board_category(html: str) -> str:
    """NoFluffJobs' own category of a posting page (``basics.category``, e.g. ``"backend"``,
    ``"businessAnalyst"``); ``""`` when it has none. Translated by ``role_category_for``."""
    return str((_posting(html).get("basics") or {}).get("category") or "").strip()
