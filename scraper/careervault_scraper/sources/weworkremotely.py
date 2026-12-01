"""We Work Remotely scraper: the board's programming category RSS feeds, software/IT roles
only (the categories also carry miscategorised non-tech jobs). A remote-only board."""

from __future__ import annotations

import logging
import re

import httpx
from bs4 import BeautifulSoup, NavigableString
from careervault_jobparse.text.salary import salary_from_text

from careervault_scraper.fetch import HEADERS
from careervault_scraper.sources._helpers import html_to_text, is_software_title, join_fields, parse_rss

log = logging.getLogger(__name__)

NAME = "WeWorkRemotely"
FEEDS = (
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
)
URL = FEEDS[0]
DOMAINS = ("weworkremotely.com",)

_SKIPPED_FACTS = {"posted on", "apply before"}


def parse_jobs(xml_text: str) -> list[dict]:
    """Job links of one RSS feed. Item titles are "Company: Role"; the role is tested."""
    jobs: list[dict] = []
    for item in parse_rss(xml_text):
        title, link = item.get("title") or "", item.get("link")
        if not title or not link:
            continue
        role = title.split(":", 1)[1].strip() if ":" in title else title
        if is_software_title(role):
            jobs.append({"link": link})
    return jobs


def fetch_jobs() -> list[dict]:
    """Jobs of every feed; raises only when every feed failed."""
    jobs: list[dict] = []
    errors: list[Exception] = []
    for feed in FEEDS:
        try:
            resp = httpx.get(feed, headers=HEADERS, follow_redirects=True, timeout=60)
            resp.raise_for_status()
            jobs.extend(parse_jobs(resp.text))
        except Exception as exc:  # noqa: BLE001 - one broken feed must not hide the others
            log.warning("WeWorkRemotely feed %s failed: %s", feed, exc)
            errors.append(exc)
    if len(errors) == len(FEEDS):
        raise errors[-1]
    return list({job["link"]: job for job in jobs}.values())


def _container(soup: BeautifulSoup):
    return soup.select_one("section.lis-container") or soup.select_one(".lis-container")


def _facts(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """The "About the job" sidebar as (label, value) pairs: Job type, Salary, Category,
    Region, Skills, ..."""
    facts = []
    for li in soup.select(".lis-container__job__sidebar__job-about__list__item"):
        label = " ".join(s.strip() for s in li.contents if isinstance(s, NavigableString) and s.strip())
        values = [el.get_text(" ", strip=True) for el in li.select(".box") if el.get_text(strip=True)]
        if not values:
            values = [el.get_text(" ", strip=True) for el in li.find_all(True, recursive=False)]
        value = ", ".join(v for v in values if v)
        if label and value and label.lower() not in _SKIPPED_FACTS:
            facts.append((label, value))
    return facts


def parse_title(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    h1 = (_container(soup) or soup).find("h1")
    return h1.get_text(" ", strip=True) if h1 else ""


def parse_company(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    el = soup.select_one(".lis-container__job__sidebar__companyDetails__info__title") or soup.select_one(
        ".lis-container__job__sidebar__companyDetails h3"
    )
    if el:
        return el.get_text(" ", strip=True)
    # og:title: "Remote <role> at <company>"
    og = soup.find("meta", attrs={"property": "og:title"})
    m = re.search(r"\s+at\s+(.+)$", (og.get("content") or "") if og else "")
    return m.group(1).strip() if m else ""


def parse_description(html: str) -> str:
    """The sidebar facts (job type, salary, region, skills) and the job description."""
    soup = BeautifulSoup(html, "html.parser")
    job = _container(soup)
    if job is None:
        return ""
    body = job.select_one(".lis-container__job__content__description") or job.select_one(
        ".lis-container__job__content"
    )
    return join_fields([*_facts(soup), ("Description:", html_to_text(body))])


def parse_salary(html: str) -> dict | None:
    """The sidebar's Salary bucket ("$50,000 - $74,999 USD", yearly); else a salary stated
    in the description."""
    soup = BeautifulSoup(html, "html.parser")
    for label, value in _facts(soup):
        if label.lower() == "salary":
            salary = salary_from_text(f"Salary: {value}")
            if salary:
                salary["period"] = salary.get("period") or "year"
                return salary
    if _container(soup) is None:
        return None
    return salary_from_text(parse_description(html))


def parse_work_mode(html: str) -> str | None:
    """Every We Work Remotely job is remote."""
    return "remote" if _container(BeautifulSoup(html, "html.parser")) is not None else None
