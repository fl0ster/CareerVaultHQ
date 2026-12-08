"""Ailleron scraper: open roles of the Kraków fintech software company, from
ailleron.com/career/job-openings/ (Next.js, server-rendered with the full list)."""

from __future__ import annotations

import httpx
from bs4 import BeautifulSoup
from careervault_jobparse.text.work_mode import work_mode_from_text

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_blocks, join_fields

NAME = "Ailleron"
URL = "https://ailleron.com/career/job-openings/"
DOMAINS = ("ailleron.com",)


def parse_jobs(html: str) -> list[dict]:
    """Job links of the listing page (each offer tile links to ``/careers/job/<slug>/``)."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[dict] = []
    seen: set[str] = set()
    for a in soup.select('a[href*="/careers/job/"]'):
        link = a["href"].split("?")[0]
        if link.startswith("/"):
            link = "https://ailleron.com" + link
        if link in seen:
            continue
        seen.add(link)
        jobs.append({"link": link})
    return jobs


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=30)
    resp.raise_for_status()
    return parse_jobs(resp.text)


def _main(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for el in soup(["script", "style", "svg", "noscript", "form"]):
        el.decompose()
    return soup.select_one("main.page-content") or soup.find("main") or soup


def parse_title(html: str) -> str:
    """Job title of a single job page (the ``<h1>`` of the hero)."""
    h1 = _main(html).find("h1")
    return h1.get_text(" ", strip=True) if h1 else ""


def parse_company(html: str) -> str:
    """Hiring company: always Ailleron (its own career site)."""
    return NAME


def _facts(main) -> dict[str, str]:
    """The labelled facts of the apply box ("Employment form", "Workplace")."""
    facts: dict[str, str] = {}
    aside = main.find("aside")
    if aside is None:
        return facts
    for p in aside.find_all("p"):
        spans = [s.get_text(" ", strip=True) for s in p.find_all("span")]
        if len(spans) >= 2 and spans[0] and spans[1]:
            facts[spans[0]] = spans[1]
    return facts


def parse_description(html: str) -> str:
    """Plain-text description of a single job page: the facts of the apply box, the
    technology tags under the title and the offer text (the column next to the apply box;
    the company-wide benefits below it are left out)."""
    main = _main(html)
    h1 = main.find("h1")
    tags_list = h1.parent.find("ul") if h1 else None
    tags = [li.get_text(" ", strip=True) for li in tags_list.find_all("li")] if tags_list else []
    aside = main.find("aside")
    column = aside.parent.find_previous_sibling("div") if aside else None
    body = html_to_blocks(str(column)) if column else ""
    facts = _facts(main)
    if not (body or facts or tags):
        return ""
    return join_fields(
        [
            ("Workplace", facts.get("Workplace")),
            ("Employment form", facts.get("Employment form")),
            ("Technologies", tags),
            ("Description:", body),
        ]
    )


def parse_work_mode(html: str) -> str | None:
    """Work mode stated in the apply box's "Workplace" ("Kraków, Remote"); ``None`` when
    it names only a city."""
    return work_mode_from_text(_facts(_main(html)).get("Workplace"))
