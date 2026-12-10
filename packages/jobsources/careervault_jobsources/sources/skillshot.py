"""Skillshot scraper: fetches every job listing of skillshot.pl (all categories, every
page of ``/jobs?page=N``). The board's category (Programowanie, Grafika i animacja, Design,
Audio, Testowanie, Zarządzanie, Inne) is a badge on each job page
(``parse_board_category``); the shared keyword rules translate all of them, "Inne" falling
back to the title."""

from __future__ import annotations

import re
import time

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_text

NAME = "Skillshot"
BASE_URL = "https://www.skillshot.pl"
URL = f"{BASE_URL}/jobs"
DOMAINS = ("skillshot.pl",)
MAX_PAGES = 20
"""Listing pages read per run at most (30 offers each; the board had 3 in 2026-12)."""
LISTING_PAGE_DELAY = 1.0
"""Seconds between two listing pages."""

_JOB_HREF = re.compile(r"^/jobs/\d+")
_USER_HREF = re.compile(r"^/users/\d+")


def parse_jobs(html: str) -> list[dict]:
    """Extract job links from the listing page HTML."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[dict] = []
    seen: set[str] = set()

    # Each job listing is an <a> tag whose href starts with /jobs/<id>
    for a in soup.find_all("a", href=_JOB_HREF):
        link = BASE_URL + a["href"]
        if link in seen:
            continue
        seen.add(link)
        jobs.append({"link": link})

    return jobs


def fetch_jobs() -> list[dict]:
    """Every listed job: ``/jobs?page=1``, ``2``, ... until a page adds no new link (past the
    last page the board answers an empty list) or ``MAX_PAGES``."""
    jobs: list[dict] = []
    seen: set[str] = set()
    for number in range(1, MAX_PAGES + 1):
        if number > 1 and LISTING_PAGE_DELAY > 0:
            time.sleep(LISTING_PAGE_DELAY)
        resp = httpx.get(URL, params={"page": number}, headers=HEADERS, follow_redirects=True, timeout=30)
        resp.raise_for_status()
        new = [job for job in parse_jobs(resp.text) if job["link"] not in seen]
        if not new:
            break
        seen.update(job["link"] for job in new)
        jobs.extend(new)
    return jobs


def parse_description(html: str) -> str:
    """Plain-text description of a single job page (used by ``description.fetch_description``)."""
    soup = BeautifulSoup(html, "html.parser")
    el = soup.find("div", id="job_presentation")
    return html_to_text(el) if el else ""


def parse_title(html: str) -> str:
    """Job title of a single job page (the ``<h1>``; falls back to ``<title>``)."""
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        return h1.get_text(" ", strip=True)
    title = soup.find("title")
    if not title:
        return ""

    # "<job title> dla <company> / Skillshot.pl"
    text = title.get_text(" ", strip=True)
    text = re.sub(r"\s*/\s*Skillshot\.pl\s*$", "", text)
    result = re.sub(r"\s+dla\s+.+$", "", text).strip()

    if result and result != "":
        return result

    # TODO: apply LLM to figure this out
    return ""


def parse_company(html: str) -> str:
    """Hiring company of a single job page (the ``/users/<id>`` link in the job header;
    falls back to ``<title>``)."""
    soup = BeautifulSoup(html, "html.parser")
    header = soup.find("div", id="job_presentation") or soup
    a = header.find("a", href=_USER_HREF)
    if a and a.get_text(strip=True):
        return a.get_text(" ", strip=True)
    title = soup.find("title")
    if not title:
        return ""

    text = re.sub(r"\s*/\s*Skillshot\.pl\s*$", "", title.get_text(" ", strip=True))
    m = re.search(r"\s+dla\s+(.+)$", text)
    result = m.group(1).strip() if m else ""

    if result and result != "":
        return result

    # TODO: apply LLM to figure this out
    return ""


def parse_salary(html: str) -> dict | None:
    """Salary stated in a single job page. Skillshot has no salary field: employers write
    it in the free-text offer ("Salary starting from 6,5k PLN (net)", "wynagrodzenie rzędu
    6 000 na rękę"), so only the offer body is scanned (not the page chrome), and an amount
    without a currency is taken as PLN (a Polish board)."""
    soup = BeautifulSoup(html, "html.parser")
    el = soup.find("div", id="job_presentation")
    return salary_from_text(html_to_text(el), default_currency="PLN") if el else None


def parse_location(html: str) -> str:
    """Free-text location of a single job page: what follows "w" in the job header
    ("dla <company> w Warszawa / Zdalnie"); ``""`` when the header has none."""
    soup = BeautifulSoup(html, "html.parser")
    header = soup.find("div", id="job_presentation") or soup
    marker = header.find("span", string=re.compile(r"^\s*w\s*$"))
    if marker is None:
        return ""
    parts = [s.get_text(" ") if hasattr(s, "get_text") else str(s) for s in marker.next_siblings]
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def parse_work_mode(html: str) -> str | None:
    """Work mode of a single job page (see ``careervault_jobparse.text.work_mode``). Employers state
    it in the header's location ("Warszawa (model hybrydowy)", "zdalnie", "ON-SITE in
    Poznań"), else maybe in the offer body ("praca stacjonarna w biurze"). ``None`` when
    neither states it (a bare city such as "Łódź" is not taken to mean on-site)."""
    return work_mode_from_text(parse_location(html)) or work_mode_from_text(parse_description(html))


def parse_board_category(html: str) -> str:
    """Skillshot's own category of a single job page: the ``badge-job-category`` badge next
    to the contract type (``<span class="badge badge-job-category">Testowanie</span>``);
    ``""`` when the page has none. Translated by ``role_category_for``."""
    soup = BeautifulSoup(html, "html.parser")
    badge = soup.find("span", class_="badge-job-category")
    return badge.get_text(" ", strip=True) if badge else ""
