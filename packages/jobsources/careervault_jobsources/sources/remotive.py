"""Remotive scraper: software/IT listings from the public Remotive API
(https://remotive.com/api/remote-jobs). Job pages embed a schema.org JobPosting with the
full description (the salary is stated in its first line)."""

from __future__ import annotations

import httpx

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS

NAME = "Remotive"
URL = "https://remotive.com/api/remote-jobs?category=software-development"
DOMAINS = ("remotive.com",)

CATEGORIES = frozenset(
    {
        "Software Development",
        "DevOps",
        "Data and Analytics",
        "Quality Assurance",
        "Artificial Intelligence",
        "Information Technology",
    }
)
"""Remotive categories of software/IT roles, compared case-insensitively. The public API
ignores its ``category`` parameter (it returns a delayed sample of every category)."""
_CATEGORIES = frozenset(c.lower() for c in CATEGORIES)


def parse_jobs(data: dict) -> list[dict]:
    """Job links of the API response, in the software/IT categories."""
    return [
        {"link": job["url"]}
        for job in data.get("jobs") or []
        if job.get("url") and job.get("title") and str(job.get("category") or "").lower() in _CATEGORIES
    ]


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=60)
    resp.raise_for_status()
    return parse_jobs(resp.json())


def parse_title(html: str) -> str:
    return generic.parse_title(html)


def parse_company(html: str) -> str:
    return generic.parse_company(html)


def parse_description(html: str) -> str:
    return generic.parse_description(html)


def parse_salary(html: str) -> dict | None:
    return generic.parse_salary(html)


def parse_work_mode(html: str) -> str | None:
    return generic.parse_work_mode(html)
