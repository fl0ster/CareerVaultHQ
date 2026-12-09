"""Work With Indies scraper: the Programming category of https://www.workwithindies.com
(jobs at indie game studios, any location)."""

from __future__ import annotations

import re

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_text, join_fields

NAME = "WorkWithIndies"
BASE_URL = "https://www.workwithindies.com"
URL = f"{BASE_URL}/categories/programming"
DOMAINS = ("workwithindies.com",)

_JOB_HREF = re.compile(r"^/careers/[^/?#]+")
# Currencies written with "$" that careervault_jobparse would take for USD.
_DOLLAR_CURRENCIES = re.compile(r"\b(CAD|AUD|NZD|SGD|HKD|MXN)\b")


def parse_jobs(html: str) -> list[dict]:
    """Job links of the listing page (``a.job-card`` cards linking to ``/careers/<slug>``)."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: dict[str, dict] = {}
    for a in soup.select("a.job-card[href]"):
        href = a["href"]
        if _JOB_HREF.match(href):
            link = BASE_URL + href
            jobs.setdefault(link, {"link": link})
    return list(jobs.values())


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=60)
    resp.raise_for_status()
    return parse_jobs(resp.text)


def _tag(soup: BeautifulSoup, kind: str) -> str:
    """A visible job tag: ``job-type``, ``location``, ``remote`` (Remote / Hybrid / ...)
    or ``salary`` (Webflow hides empty ones with ``w-condition-invisible``)."""
    for el in soup.select(f".tags.{kind}"):
        if "w-condition-invisible" not in (el.get("class") or []) and el.get_text(strip=True):
            return el.get_text(" ", strip=True)
    return ""


def parse_title(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.select_one("h1.job-title") or soup.find("h1")
    if h1 and h1.get_text(strip=True):
        return h1.get_text(" ", strip=True)
    # <title>: "<company> is hiring a <role>"
    m = re.search(r"\bis hiring an?\s+(.+)$", soup.title.get_text(" ", strip=True) if soup.title else "")
    return m.group(1).strip() if m else ""


def parse_company(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    a = soup.select_one(".page-hero a[href^='/work-with/']") or soup.select_one("a[href^='/work-with/']")
    if a and a.get_text(strip=True):
        return a.get_text(" ", strip=True)
    m = re.match(r"(.+?)\s+is hiring\b", soup.title.get_text(" ", strip=True) if soup.title else "")
    return m.group(1).strip() if m else ""


def parse_description(html: str) -> str:
    """The job tags (type, location, work mode, salary) and the description body."""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(".job-description.w-richtext") or soup.select_one(".job-description")
    if body is None:
        return ""
    return join_fields(
        [
            ("Employment Type", _tag(soup, "job-type")),
            ("Location", _tag(soup, "location")),
            ("Work mode", _tag(soup, "remote")),
            ("Salary", _tag(soup, "salary")),
            ("Description:", html_to_text(body)),
        ]
    )


def parse_salary(html: str) -> dict | None:
    """The salary tag ("$80,000–$120,000 CAD per year"); else one stated in the description."""
    soup = BeautifulSoup(html, "html.parser")
    text = _tag(soup, "salary")
    salary = salary_from_text(f"Salary: {text}") if text else salary_from_text(parse_description(html))
    if salary and (m := _DOLLAR_CURRENCIES.search(salary.get("raw") or "")):
        salary["currency"] = m.group(1)
    return salary


def parse_work_mode(html: str) -> str | None:
    """The work-mode tag (Remote / Hybrid / On-site); else what the description states."""
    soup = BeautifulSoup(html, "html.parser")
    return work_mode_from_text(_tag(soup, "remote")) or work_mode_from_text(parse_description(html))
