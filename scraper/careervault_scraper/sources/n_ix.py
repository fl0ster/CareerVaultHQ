"""N-iX scraper: remote software roles of the global software engineering company, from
careers.n-ix.com/jobs/ (WordPress, server-rendered, 9 offers a page).

The listing is scoped with the board's own filters (``SUBCATEGORIES`` x remote work
type); its paginated result pages are followed."""

from __future__ import annotations

import re
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_scraper.fetch import HEADERS
from careervault_scraper.sources._helpers import html_to_blocks, join_fields

NAME = "N-iX"
BASE_URL = "https://careers.n-ix.com"
DOMAINS = ("careers.n-ix.com",)

SUBCATEGORIES = (
    ".NET",
    "Architecture",
    "Automation QC",
    "Data Management",
    "DevOps",
    "Engineering Management",
    "Enterprise Platform",
    "General QC",
    "Java",
    "JavaScript",
    "Manual QC",
    "Python",
    "Rare Technologies",
    "Scala",
    "Security Engineering",
    "Workflow Engineering",
)
"""The board's engineering subcategories (``subcat[]``); the others are management,
business analysis, design, finance and the like."""
WORK_TYPES = ("Remote",)
"""The board's ``work_type[]`` filter ("Remote" / "Office based")."""

QUERY = urlencode([("subcat[]", s) for s in SUBCATEGORIES] + [("work_type[]", w) for w in WORK_TYPES])
URL = f"{BASE_URL}/jobs/?{QUERY}"
MAX_PAGES = 30

_JOB_HREF = re.compile(r"^(?:https://careers\.n-ix\.com)?/jobs/\d+[^/]*/?$")


def parse_jobs(html: str) -> list[dict]:
    """Job links of one listing page (``/jobs/<id>-<slug>/``)."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[dict] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=_JOB_HREF):
        href = a["href"].split("?")[0]
        link = BASE_URL + href if href.startswith("/") else href
        if link not in seen:
            seen.add(link)
            jobs.append({"link": link})
    return jobs


def has_next_page(html: str) -> bool:
    """Whether a listing page links to a next result page."""
    return BeautifulSoup(html, "html.parser").select_one(".pagination a.next") is not None


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=30) as client:
        for page in range(1, MAX_PAGES + 1):
            url = URL if page == 1 else f"{BASE_URL}/jobs/page/{page}/?{QUERY}"
            resp = client.get(url)
            resp.raise_for_status()
            new = [job for job in parse_jobs(resp.text) if job["link"] not in seen]
            seen.update(job["link"] for job in new)
            jobs.extend(new)
            if not new or not has_next_page(resp.text):
                break
    return jobs


def _details(soup: BeautifulSoup) -> section:
    return soup.select_one("section.job-details-new") or soup


def parse_title(html: str) -> str:
    """Job title of a single job page (``h1.job-title``, with the requisition number:
    "Middle Python Engineer (#6105)")."""
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.select_one("h1.job-title") or soup.find("h1")
    return h1.get_text(" ", strip=True) if h1 else ""


def parse_company(html: str) -> str:
    """Hiring company: always N-iX (its own career site)."""
    return NAME


def _facts(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """The labelled facts of ``.job-info`` ("Work type", "Technical Level", "Job Category",
    "Project"): a grid of ``<div><b>Label:</b></div><div>value</div>`` pairs."""
    info = soup.select_one(".job-info")
    if info is None:
        return []
    cells = [c.get_text(" ", strip=True) for c in info.find_all("div", recursive=False)]
    facts = []
    for label, value in zip(cells[::2], cells[1::2], strict=False):
        if label and value:
            facts.append((label.rstrip(":").strip(), value))
    return facts


def parse_description(html: str) -> str:
    """Plain-text description of a single job page: the location, the ``.job-info`` facts
    and the ``.section-description`` text; the apply form is left out."""
    soup = BeautifulSoup(html, "html.parser")
    location = soup.select_one(".location-info")
    body = soup.select_one(".section-description")
    facts = _facts(soup)
    if body is None and not facts:
        return ""
    return join_fields(
        [
            ("Location", location.get_text(" ", strip=True) if location else ""),
            *facts,
            ("Description:", html_to_blocks(str(body)) if body else ""),
        ]
    )


def parse_work_mode(html: str) -> str | None:
    """Work mode of the "Work type" fact ("Remote", "Office/Remote", "Office")."""
    work_type = dict(_facts(BeautifulSoup(html, "html.parser"))).get("Work type")
    return work_mode_from_text(work_type)
