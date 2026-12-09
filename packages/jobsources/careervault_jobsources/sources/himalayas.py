"""Himalayas scraper: software/IT roles from the public Himalayas API
(https://himalayas.app/jobs/api, remote jobs only, newest first, cursor pagination).

Job pages sit behind a Cloudflare challenge and the API has no per-job lookup, so the
``fetch_page`` hook builds each page from the API record (a schema.org JobPosting) that
``fetch_jobs`` already got; a link not seen yet is looked up by walking the API lazily."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime

import httpx

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import (
    format_jobposting,
    is_software_title,
    jobposting_page,
    join_fields,
    jsonld_jobposting,
)

log = logging.getLogger(__name__)

NAME = "Himalayas"
URL = "https://himalayas.app/jobs/api"
DOMAINS = ("himalayas.app",)

PAGE_SIZE = 20
"""The API caps every page at 20."""
MAX_PAGES = 50
"""~1000 newest jobs."""
PAGE_DELAY = 1.0
"""Seconds between requests; the API rate-limits bursts."""
JOB_PAGE_DELAY = 0
"""``fetch_page`` serves job pages from the API records already walked (it waits
``PAGE_DELAY`` itself when it must walk further), so the pipeline need not pace it."""

_PERIODS = {"annual": "YEAR", "yearly": "YEAR", "monthly": "MONTH", "weekly": "WEEK", "daily": "DAY", "hourly": "HOUR"}

_cache: dict[str, dict] = {}
"""API job records by link (``guid`` and ``applicationLink``, no trailing slash)."""
_walk: dict = {"cursor": None, "pages": 0, "done": False}
"""Where the lazy lookup of ``_find_job`` stopped walking the API."""


def _key(url: str) -> str:
    return url.split("?", 1)[0].rstrip("/")


def _remember(job: dict) -> None:
    for link in (job.get("guid"), job.get("applicationLink")):
        if link:
            _cache.setdefault(_key(link), job)


def _link(job: dict) -> str | None:
    """The job page URL (``guid``; ``applicationLink`` is the same page plus ``utm_source``)."""
    link = job.get("guid") or job.get("applicationLink")
    return _key(link) if link else None


def parse_jobs(data: dict) -> list[dict]:
    """Job links of one API page: software/IT roles (Himalayas is remote-only)."""
    jobs: list[dict] = []
    for job in data.get("jobs") or []:
        link = _link(job)
        if not link or not is_software_title(job.get("title") or ""):
            continue
        jobs.append({"link": link})
    return jobs


def _get_page(cursor: str | None) -> dict | None:
    """One API page; ``None`` when rate limited."""
    params: dict = {"limit": PAGE_SIZE}
    if cursor:
        params["cursor"] = cursor
    resp = httpx.get(URL, params=params, headers=HEADERS, timeout=60)
    if resp.status_code == 429:
        return None
    resp.raise_for_status()
    return resp.json()


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    cursor = None
    for page in range(MAX_PAGES):
        if page:
            time.sleep(PAGE_DELAY)
        data = _get_page(cursor)
        if data is None:
            log.warning("Himalayas rate limited at page %d; keeping %d jobs", page + 1, len(jobs))
            break
        for job in data.get("jobs") or []:
            _remember(job)
        jobs.extend(parse_jobs(data))
        cursor = data.get("nextCursor")
        if not cursor or not data.get("jobs"):
            break
    return list({job["link"]: job for job in jobs}.values())


def _find_job(url: str) -> dict | None:
    """The API record of ``url``: from the cache, else by walking the newest-first API only
    as far as needed (pages walked are kept for later lookups)."""
    key = _key(url)
    while key not in _cache and not _walk["done"] and _walk["pages"] < MAX_PAGES:
        if _walk["pages"]:
            time.sleep(PAGE_DELAY)
        try:
            data = _get_page(_walk["cursor"])
        except httpx.HTTPError as exc:
            log.warning("Himalayas lookup failed: %s", exc)
            data = None
        if data is None:
            _walk["done"] = True
            break
        _walk["pages"] += 1
        for job in data.get("jobs") or []:
            _remember(job)
        _walk["cursor"] = data.get("nextCursor")
        if not _walk["cursor"] or not data.get("jobs"):
            _walk["done"] = True
    return _cache.get(key)


def _date(epoch) -> str | None:
    try:
        return datetime.fromtimestamp(int(epoch), UTC).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def _utc(offset) -> str:
    try:
        value = float(offset)
    except (TypeError, ValueError):
        return str(offset)
    return f"UTC{value:+g}"


def to_jobposting(job: dict) -> dict:
    """An API job record as schema.org ``JobPosting`` fields."""
    posting: dict = {
        "title": job.get("title") or "",
        "hiringOrganization": {"@type": "Organization", "name": job.get("companyName") or ""},
        "description": job.get("description") or job.get("excerpt") or "",
        "datePosted": _date(job.get("pubDate")),
        "validThrough": _date(job.get("expiryDate")),
        "employmentType": job.get("employmentType"),
        "jobLocationType": "TELECOMMUTE",
        "applicantLocationRequirements": [
            {"@type": "Country", "name": str(r)} for r in job.get("locationRestrictions") or []
        ],
        "experienceRequirements": ", ".join(job.get("seniority") or []),
        "occupationalCategory": ", ".join(job.get("categories") or []),
        "timezoneRestrictions": ", ".join(_utc(t) for t in job.get("timezoneRestrictions") or []),
        "url": _link(job),
    }
    lo, hi = job.get("minSalary"), job.get("maxSalary")
    if lo or hi:
        posting["baseSalary"] = {
            "@type": "MonetaryAmount",
            "currency": job.get("currency"),
            "value": {
                "@type": "QuantitativeValue",
                "minValue": lo,
                "maxValue": hi,
                "unitText": _PERIODS.get(str(job.get("salaryPeriod") or "").lower(), ""),
            },
        }
    return {k: v for k, v in posting.items() if v not in (None, "", [])}


def fetch_page(url: str) -> str:
    """The job page built from its API record (``""`` when the API does not list it)."""
    job = _find_job(url)
    return jobposting_page(to_jobposting(job)) if job else ""


def parse_title(html: str) -> str:
    return generic.parse_title(html)


def parse_company(html: str) -> str:
    return generic.parse_company(html)


def parse_description(html: str) -> str:
    """The ``JobPosting`` as text, with the seniority, categories and time zones the API
    adds put before the description."""
    ld = jsonld_jobposting(html)
    if not ld:
        return generic.parse_description(html)
    text = format_jobposting(ld)
    extra = join_fields(
        [
            ("Seniority", ld.get("experienceRequirements")),
            ("Categories", ld.get("occupationalCategory")),
            ("Timezones", ld.get("timezoneRestrictions")),
        ]
    )
    if not extra:
        return text
    head, sep, body = text.partition("\nDescription:\n")
    return f"{head}\n{extra}{sep}{body}" if sep else f"{text}\n{extra}"


def parse_salary(html: str) -> dict | None:
    return generic.parse_salary(html)


def parse_work_mode(html: str) -> str | None:
    return generic.parse_work_mode(html)


def fetch_description(url: str) -> str:
    """Description of a Himalayas job URL from the API (``POST /v1/extract``)."""
    page = fetch_page(url)
    return parse_description(page) if page else ""
