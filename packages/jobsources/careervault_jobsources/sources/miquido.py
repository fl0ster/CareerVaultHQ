"""Miquido scraper: open roles of the Kraków software house, from
careers.miquido.com/job-offers/ (WordPress, server-rendered).

Each role is listed once per category with Junior / Regular / Senior level pills; only
the levels that are open carry a link, so one role can yield several job pages (whose
``<h1>`` is the same: the level is added to the title)."""

from __future__ import annotations

import re

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.salary import salary_from_text

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_blocks, join_fields

NAME = "Miquido"
URL = "https://careers.miquido.com/job-offers/"
DOMAINS = ("careers.miquido.com",)


def parse_jobs(html: str) -> list[dict]:
    """Job links of the listing page: the linked level pills of every ``.job`` row."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[dict] = []
    seen: set[str] = set()
    for a in soup.select(".job .levels a[href]"):
        link = a["href"].strip()
        if link and link not in seen:
            seen.add(link)
            jobs.append({"link": link})
    return jobs


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=30)
    resp.raise_for_status()
    return parse_jobs(resp.text)


def _soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for el in soup(["script", "style", "svg", "noscript", "form"]):
        el.decompose()
    return soup


def parse_title(html: str) -> str:
    """Job title of a single job page: the ``<h1>`` plus the page's level ("Product Manager
    (Regular)"), as each level of a role has its own page."""
    soup = _soup(html)
    h1 = soup.select_one(".offer-details h1") or soup.find("h1")
    if h1 is None:
        return ""
    title = h1.get_text(" ", strip=True)
    level = soup.select_one(".offer-details .level .current")
    level_text = level.get_text(" ", strip=True) if level else ""
    if level_text and level_text.lower() not in title.lower():
        return f"{title} ({level_text})"
    return title


def parse_company(html: str) -> str:
    """Hiring company: always Miquido (its own career site)."""
    return NAME


def _info(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """The header's info boxes as (icon name, text), e.g. ("money", "11 760 - 15 960 PLN
    net B2B"), ("people", "Team of 7")."""
    boxes = []
    for box in soup.select(".offer-details .info .box"):
        img = box.find("img")
        src = (img.get("data-src") or img.get("src") or "") if img else ""
        match = re.search(r"ic-([\w-]+)\.svg", src)
        text = re.sub(r"[ \t]+", " ", box.get_text("\n", strip=True))
        if text:
            boxes.append((match.group(1) if match else "", text))
    return boxes


def parse_description(html: str) -> str:
    """Plain-text description of a single job page: the header's info boxes (salary, team,
    tools) and the ``.job-details`` sections (tasks, must have, nice to have, ...); the
    "Ready to join us?" apply section is left out."""
    soup = _soup(html)
    sections = []
    for div in soup.select(".job-details"):
        if div.get("id") == "join":
            continue
        text = html_to_blocks(str(div))
        heading = div.find(["h2", "h3"])
        if heading is not None:  # "Tasks\n..." -> "Tasks:\n..."
            title = heading.get_text(" ", strip=True)
            text = re.sub(rf"^{re.escape(title)}\n", f"{title}:\n", text, count=1)
        if text:
            sections.append(text)
    details = [text.replace("\n", ", ") for _, text in _info(soup)]
    if not sections and not details:
        return ""
    return join_fields([("Details", details), ("Description:", "\n\n".join(sections))])


def parse_salary(html: str) -> dict | None:
    """Salary of the header's money box ("11 760 - 15 960 PLN net B2B")."""
    for icon, text in _info(_soup(html)):
        if icon == "money":
            return salary_from_text(text, default_currency="PLN")
    return None
