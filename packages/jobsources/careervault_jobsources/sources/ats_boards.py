"""ATS boards scraper: remote software roles from the public, keyless job-board APIs of the
three big applicant-tracking systems (Greenhouse, Lever, Ashby) for a list of companies.

Add a company by finding which ATS its careers page's "apply" links point to and appending
``(ats, board slug, display name)`` to ``BOARDS``. Verify a slug with e.g.

- https://boards-api.greenhouse.io/v1/boards/<slug>/jobs
- https://api.lever.co/v0/postings/<slug>?mode=json
- https://api.ashbyhq.com/posting-api/job-board/<slug>

Job pages are built from the per-job APIs (``fetch_page``) as schema.org ``JobPosting``
pages and parsed by ``careervault_jobsources.generic``. Ashby has no per-job API: the job is
looked up in its board, cached per run (``_ASHBY_BOARDS``).
"""

from __future__ import annotations

import html as html_lib
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import httpx
from careervault_jobparse.text.salary import salary_from_jobposting
from careervault_jobparse.text.work_mode import REMOTE, work_mode_from_jobposting, work_mode_from_text, work_modes_in

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import is_software_title, jobposting_page, jsonld_jobposting

log = logging.getLogger(__name__)

NAME = "ATS boards (Greenhouse, Lever, Ashby)"
URL = "https://boards-api.greenhouse.io/v1/boards"
DOMAINS = ("greenhouse.io", "lever.co", "ashbyhq.com")

# (ats, board slug, company display name). Slugs verified to return listings on 2026-12-01.
BOARDS: list[tuple[str, str, str]] = [
    # --- games ---
    ("greenhouse", "scopely", "Scopely"),
    ("greenhouse", "bungie", "Bungie"),
    ("greenhouse", "epicgames", "Epic Games"),
    ("greenhouse", "remedy", "Remedy Entertainment"),
    ("greenhouse", "wooga", "Wooga"),
    ("greenhouse", "vgw", "VGW"),
    ("greenhouse", "discord", "Discord"),
    # --- fintech / consumer mobile ---
    ("greenhouse", "n26", "N26"),
    ("greenhouse", "monzo", "Monzo"),
    ("greenhouse", "bitpanda", "Bitpanda"),
    ("greenhouse", "wolt", "Wolt"),
    ("greenhouse", "duolingo", "Duolingo"),
    ("greenhouse", "reddit", "Reddit"),
    ("greenhouse", "proton", "Proton"),
    ("lever", "spotify", "Spotify"),
    ("ashby", "pleo", "Pleo"),
    ("ashby", "docplanner", "Docplanner"),
    ("ashby", "brainly", "Brainly"),
    # --- remote-first dev tooling / platforms ---
    ("greenhouse", "gitlab", "GitLab"),
    ("greenhouse", "mozilla", "Mozilla"),
    ("greenhouse", "cloudflare", "Cloudflare"),
    ("greenhouse", "elastic", "Elastic"),
    ("greenhouse", "grafanalabs", "Grafana Labs"),
    ("greenhouse", "vercel", "Vercel"),
    ("greenhouse", "figma", "Figma"),
    ("greenhouse", "pandadoc", "PandaDoc"),
    ("ashby", "posthog", "PostHog"),
    ("ashby", "linear", "Linear"),
    ("ashby", "supabase", "Supabase"),
    ("ashby", "zapier", "Zapier"),
    ("ashby", "notion", "Notion"),
    ("ashby", "modal", "Modal"),
    ("ashby", "replit", "Replit"),
    ("ashby", "cursor", "Cursor"),
    ("ashby", "perplexity", "Perplexity"),
    ("ashby", "elevenlabs", "ElevenLabs"),
    ("ashby", "lovable", "Lovable"),
    ("ashby", "n8n", "n8n"),
    ("ashby", "ramp", "Ramp"),
]

MAX_WORKERS = 8
TIMEOUT = 60

GREENHOUSE_API = "https://boards-api.greenhouse.io/v1/boards/{slug}"
GREENHOUSE_JOB_URL = "https://job-boards.greenhouse.io/{slug}/jobs/{id}"
LEVER_HOSTS = ("api.lever.co", "api.eu.lever.co")
ASHBY_API = "https://api.ashbyhq.com/posting-api/job-board/{slug}"

_GH_RE = re.compile(r"greenhouse\.io/(?:([^/?#]+)/jobs/(\d+)|embed/job_app\?(?:.*&)?for=([^&]+)&token=(\d+))")
_LV_RE = re.compile(r"jobs\.(eu\.)?lever\.co/([^/?#]+)/([0-9a-f-]{36})")
_AB_RE = re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})")

_ASHBY_BOARDS: dict[str, dict] = {}
"""Ashby board responses of this run, keyed by lowercased slug (``fetch_page`` looks jobs up
here instead of refetching the board for every job)."""

_LOCATION_TYPES = {"remote": "TELECOMMUTE", "hybrid": "HYBRID", "office": "ONSITE"}
_SALARY_UNITS = {"hour": "HOUR", "day": "DAY", "week": "WEEK", "month": "MONTH", "year": "YEAR"}


def _display_name(ats: str, slug: str) -> str:
    for board_ats, board_slug, name in BOARDS:
        if board_ats == ats and board_slug.lower() == slug.lower():
            return name
    return slug


def _location_type(text: str | None) -> str | None:
    """``JobPosting.jobLocationType`` for a workplace / location text: ``TELECOMMUTE`` for
    remote, else the (non-standard) ``HYBRID`` / ``ONSITE`` read by ``parse_work_mode``."""
    return _LOCATION_TYPES.get(work_mode_from_text(text) or "")


def _is_remote(text: str | None) -> bool:
    return REMOTE in work_modes_in(text)


def _salary_unit(text: str | None) -> str:
    """schema.org ``unitText`` named in ``text`` ("per-hour-wage", "1 YEAR"); ``YEAR`` by default."""
    for word, unit in _SALARY_UNITS.items():
        if word in (text or "").lower():
            return unit
    return "YEAR"


def _base_salary(lo, hi, currency, unit: str) -> dict | None:
    if lo is None and hi is None:
        return None
    return {"@type": "MonetaryAmount", "currency": currency, "value": {"minValue": lo, "maxValue": hi, "unitText": unit}}


def _places(names: list) -> list[dict]:
    names = list(dict.fromkeys(n for n in names if isinstance(n, str) and n.strip()))
    return [{"@type": "Place", "address": {"addressLocality": n}} for n in names]


def _get_json(url: str, **params):
    resp = httpx.get(url, params=params or None, headers=HEADERS, timeout=TIMEOUT, follow_redirects=True)
    resp.raise_for_status()
    return resp.json()


# --- listings (pure parsers of the board APIs) ---


def greenhouse_jobs(data: dict, slug: str) -> list[dict]:
    """``{link, title, remote}`` of a Greenhouse board response. Links are the hosted board
    URL (``absolute_url`` may be a company careers page that does not name the board)."""
    out = []
    for j in data.get("jobs") or []:
        if not j.get("id"):
            continue
        out.append(
            {
                "link": GREENHOUSE_JOB_URL.format(slug=slug, id=j["id"]),
                "title": j.get("title") or "",
                "remote": _is_remote((j.get("location") or {}).get("name")),
            }
        )
    return out


def lever_jobs(data: list) -> list[dict]:
    """``{link, title, remote}`` of a Lever postings response."""
    out = []
    for j in data or []:
        workplace = (j.get("workplaceType") or "").lower()
        if workplace in ("remote", "hybrid", "onsite"):
            remote = workplace == "remote"
        else:
            cats = j.get("categories") or {}
            remote = _is_remote(" / ".join([cats.get("location") or "", *(cats.get("allLocations") or [])]))
        out.append({"link": j.get("hostedUrl"), "title": j.get("text") or "", "remote": remote})
    return out


def ashby_jobs(data: dict) -> list[dict]:
    """``{link, title, remote}`` of an Ashby job-board response (unlisted jobs skipped)."""
    out = []
    for j in data.get("jobs") or []:
        if j.get("isListed") is False:
            continue
        if j.get("workplaceType"):
            remote = j["workplaceType"].lower() == "remote"
        else:
            remote = bool(j.get("isRemote")) or _is_remote(j.get("location"))
        out.append({"link": j.get("jobUrl"), "title": j.get("title") or "", "remote": remote})
    return out


def _lever_postings(slug: str, hosts: tuple[str, ...] = LEVER_HOSTS) -> list:
    for host in hosts:
        resp = httpx.get(f"https://{host}/v0/postings/{slug}", params={"mode": "json"}, headers=HEADERS, timeout=TIMEOUT)
        if resp.status_code == 200 and isinstance(data := resp.json(), list) and data:
            return data
    raise LookupError(f"no Lever postings for {slug!r}")


def _ashby_board(slug: str, *, refresh: bool = False) -> dict:
    key = slug.lower()
    if refresh or key not in _ASHBY_BOARDS:
        _ASHBY_BOARDS[key] = _get_json(ASHBY_API.format(slug=slug), includeCompensation="true")
    return _ASHBY_BOARDS[key]


def _board_jobs(ats: str, slug: str) -> list[dict]:
    if ats == "greenhouse":
        return greenhouse_jobs(_get_json(GREENHOUSE_API.format(slug=slug) + "/jobs"), slug)
    if ats == "lever":
        return lever_jobs(_lever_postings(slug))
    if ats == "ashby":
        return ashby_jobs(_ashby_board(slug, refresh=True))
    raise ValueError(f"unknown ATS {ats!r}")


def _fetch_board(board: tuple[str, str, str]) -> list[dict] | None:
    """Remote software roles of one board; ``None`` when the board could not be fetched."""
    ats, slug, _ = board
    try:
        rows = _board_jobs(ats, slug)
    except Exception as exc:  # noqa: BLE001 - one dead board must not fail the source
        log.warning("ATS board %s/%s failed: %s", ats, slug, exc)
        return None
    kept = [r for r in rows if r["link"] and r["remote"] and is_software_title(r["title"])]
    log.info("ATS board %s/%s: %d open, %d kept", ats, slug, len(rows), len(kept))
    return kept


def fetch_jobs() -> list[dict]:
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        results = list(ex.map(_fetch_board, BOARDS))
    if BOARDS and all(r is None for r in results):
        raise RuntimeError(f"all {len(BOARDS)} ATS boards failed")
    links = dict.fromkeys(r["link"] for rows in results if rows for r in rows)
    return [{"link": link} for link in links]


# --- job pages (per-job APIs -> schema.org JobPosting) ---


def greenhouse_posting(j: dict, slug: str) -> dict:
    """schema.org ``JobPosting`` fields of a Greenhouse job (``?pay_transparency=true``)."""
    location = (j.get("location") or {}).get("name")
    offices = [o.get("name") for o in j.get("offices") or []]
    pay = next((p for p in j.get("pay_input_ranges") or [] if isinstance(p, dict)), None)
    salary = None
    if pay:
        cents = [pay.get("min_cents"), pay.get("max_cents")]
        lo, hi = (c / 100 if isinstance(c, int | float) else None for c in cents)
        salary = _base_salary(lo, hi, pay.get("currency_type"), _salary_unit(pay.get("title")))
    return {
        "title": j.get("title") or "",
        "hiringOrganization": {"@type": "Organization", "name": j.get("company_name") or _display_name("greenhouse", slug)},
        "description": html_lib.unescape(j.get("content") or ""),
        "datePosted": j.get("first_published") or j.get("updated_at"),
        "jobLocation": _places([location, *offices]),
        "jobLocationType": _location_type(" / ".join(filter(None, [location, *offices]))),
        "baseSalary": salary,
    }


def lever_posting(j: dict, slug: str) -> dict:
    """schema.org ``JobPosting`` fields of a Lever posting."""
    cats = j.get("categories") or {}
    parts = [j.get("description") or ""]
    for lst in j.get("lists") or []:
        parts.append(f"<h3>{html_lib.escape(lst.get('text') or '')}</h3>{lst.get('content') or ''}")
    parts.append(j.get("additional") or "")
    workplace = (j.get("workplaceType") or "").lower()
    created = j.get("createdAt")
    sal = j.get("salaryRange") or {}
    return {
        "title": j.get("text") or "",
        "hiringOrganization": {"@type": "Organization", "name": _display_name("lever", slug)},
        "description": "\n".join(p for p in parts if p),
        "datePosted": datetime.fromtimestamp(created / 1000, UTC).isoformat() if isinstance(created, int | float) else None,
        "employmentType": cats.get("commitment"),
        "jobLocation": _places([cats.get("location"), *(cats.get("allLocations") or [])]),
        "jobLocationType": _location_type(workplace) or _location_type(cats.get("location")),
        "baseSalary": _base_salary(sal.get("min"), sal.get("max"), sal.get("currency"), _salary_unit(sal.get("interval"))),
    }


def ashby_posting(j: dict, slug: str) -> dict:
    """schema.org ``JobPosting`` fields of a job from an Ashby board (``includeCompensation``)."""
    workplace = j.get("workplaceType") or ("Remote" if j.get("isRemote") else "")
    comp = j.get("compensation") or {}
    pay = next(
        (c for c in comp.get("summaryComponents") or [] if isinstance(c, dict) and c.get("compensationType") == "Salary"),
        None,
    )
    salary = None
    if pay:
        salary = _base_salary(
            pay.get("minValue"), pay.get("maxValue"), pay.get("currencyCode"), _salary_unit(pay.get("interval"))
        )
    locations = [j.get("location"), *((s or {}).get("location") for s in j.get("secondaryLocations") or [])]
    return {
        "title": (j.get("title") or "").strip(),
        "hiringOrganization": {"@type": "Organization", "name": _display_name("ashby", slug)},
        "description": j.get("descriptionHtml") or html_lib.escape(j.get("descriptionPlain") or ""),
        "datePosted": j.get("publishedAt"),
        "employmentType": j.get("employmentType"),
        "jobLocation": _places(locations),
        "jobLocationType": _location_type(workplace),
        "baseSalary": salary,
    }


def _posting(url: str) -> dict | None:
    """schema.org ``JobPosting`` fields of the job at ``url``; ``None`` when no ATS link."""
    if m := _GH_RE.search(url):
        slug, job_id = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        data = _get_json(GREENHOUSE_API.format(slug=slug) + f"/jobs/{job_id}", pay_transparency="true")
        return greenhouse_posting(data, slug)
    if m := _LV_RE.search(url):
        eu, slug, job_id = bool(m.group(1)), m.group(2), m.group(3)
        hosts = LEVER_HOSTS[::-1] if eu else LEVER_HOSTS
        for host in hosts:
            resp = httpx.get(f"https://{host}/v0/postings/{slug}/{job_id}", headers=HEADERS, timeout=TIMEOUT)
            if resp.status_code == 200:
                return lever_posting(resp.json(), slug)
        raise LookupError(f"Lever posting {slug}/{job_id} not found")
    if m := _AB_RE.search(url):
        slug, job_id = m.group(1), m.group(2)
        for refresh in (False, True):  # a job newer than the cached board: refetch once
            job = next((j for j in _ashby_board(slug, refresh=refresh).get("jobs") or [] if j.get("id") == job_id), None)
            if job is not None:
                return ashby_posting(job, slug)
        raise LookupError(f"Ashby job {slug}/{job_id} not on its board")
    return None


def fetch_page(url: str) -> str:
    """A ``JobPosting`` page built from the ATS API (``""`` for a link of no known ATS)."""
    posting = _posting(url)
    if posting is None:
        return ""
    return jobposting_page({k: v for k, v in posting.items() if v not in (None, "", [])})


def fetch_description(url: str) -> str:
    """Description of an ATS job from its API (``POST /v1/extract``)."""
    page = fetch_page(url)
    return generic.parse_description(page) if page else ""


def parse_title(html: str) -> str:
    return generic.parse_title(html)


def parse_company(html: str) -> str:
    return generic.parse_company(html)


def parse_description(html: str) -> str:
    return generic.parse_description(html)


def parse_salary(html: str) -> dict | None:
    """``baseSalary`` of the page's ``JobPosting`` (Greenhouse pay ranges, Lever
    ``salaryRange``, Ashby compensation); ``None`` when absent."""
    return salary_from_jobposting(jsonld_jobposting(html))


def parse_work_mode(html: str) -> str | None:
    """Work mode from the page's ``JobPosting.jobLocationType`` (``TELECOMMUTE``, or the
    ``HYBRID`` / ``ONSITE`` set by ``fetch_page``); ``None`` when it states none."""
    ld = jsonld_jobposting(html)
    return work_mode_from_jobposting(ld) or work_mode_from_text(str((ld or {}).get("jobLocationType") or ""))
