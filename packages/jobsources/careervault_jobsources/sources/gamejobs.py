"""GameJobs.co scraper: the remote-filtered Atom feed
(https://gamejobs.co/?location=remote&format=atom), game programming roles only. Job pages
embed a schema.org JobPosting with the full description."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import httpx

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS

NAME = "GameJobs"
URL = "https://gamejobs.co/?location=remote&format=atom"
DOMAINS = ("gamejobs.co",)

_ATOM = "{http://www.w3.org/2005/Atom}"

TITLE_RE = re.compile(
    r"unity|unreal|c#|c\+\+|programmer|engineer|developer|technical|gameplay|"
    r"backend|back.?end|server|network|multiplayer|tools|lead|architect",
    re.I,
)
"""Game boards use their own vocabulary: anything engineering-flavoured."""
EXCLUDE_RE = re.compile(
    r"\b(qa|test|artist|art|animator|designer|writer|audio|sound|marketing|community|producer|recruit\w*)\b", re.I
)
"""Other game disciplines (art, design, audio, production, QA, ...)."""


def is_programming_role(role: str) -> bool:
    return bool(TITLE_RE.search(role)) and not EXCLUDE_RE.search(role)


def parse_jobs(xml_text: str) -> list[dict]:
    """Job links of the Atom feed. Entry titles are "Role at Company"; the role is tested."""
    root = ET.fromstring(xml_text)
    jobs: list[dict] = []
    for entry in root.iter(f"{_ATOM}entry"):
        title = (entry.findtext(f"{_ATOM}title") or "").strip()
        link_el = entry.find(f"{_ATOM}link")
        link = (link_el.get("href") if link_el is not None else None) or entry.findtext(f"{_ATOM}id")
        if not title or not link:
            continue
        if is_programming_role(title.rsplit(" at ", 1)[0]):
            jobs.append({"link": link.strip()})
    return jobs


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=60)
    resp.raise_for_status()
    return parse_jobs(resp.text)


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
