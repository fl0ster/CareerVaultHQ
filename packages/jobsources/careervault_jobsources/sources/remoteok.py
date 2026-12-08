"""Remote OK scraper: the newest ~100 listings of the public Remote OK API
(https://remoteok.com/api), software/IT roles only. Remote OK's terms ask that listings link
back to remoteok.com, which the stored link does.

Job pages embed a schema.org JobPosting, but its description is cut to ~1000 characters:
the full text is the page's ``div.markdown``."""

from __future__ import annotations

from urllib.parse import urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import format_jobposting, html_to_text, is_software_title, jsonld_jobposting

NAME = "RemoteOK"
URL = "https://remoteok.com/api"
DOMAINS = ("remoteok.com", "remoteok.io")


def _canonical(link: str) -> str:
    """The API spells the host ``remoteOK.com``; store links lowercased."""
    parts = urlparse(link)
    return urlunparse(parts._replace(netloc=parts.netloc.lower()))


def parse_jobs(data: list) -> list[dict]:
    """Job links of the API response (its first element is a legal notice)."""
    jobs: list[dict] = []
    for job in data:
        if not isinstance(job, dict) or "position" not in job:
            continue
        link = job.get("url")
        if not link or not is_software_title(job.get("position") or ""):
            continue
        jobs.append({"link": _canonical(link)})
    return jobs


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=60)
    resp.raise_for_status()
    return parse_jobs(resp.json())


def _full_description(html: str) -> str:
    """The job's full description (``div.markdown`` of the expanded job row); the page
    writes newlines as literal ``\\n``."""
    soup = BeautifulSoup(html, "html.parser")
    el = soup.select_one("tr.expand.active div.markdown") or soup.select_one("div.markdown")
    if el is None:
        return ""
    return html_to_text(BeautifulSoup(el.decode_contents().replace("\\n", "<br>"), "html.parser"))


def parse_title(html: str) -> str:
    return generic.parse_title(html)


def parse_company(html: str) -> str:
    return generic.parse_company(html)


def parse_description(html: str) -> str:
    """The page's ``JobPosting`` as text, with the full description from the page body."""
    ld = jsonld_jobposting(html)
    full = _full_description(html)
    if not ld:
        return full or generic.parse_description(html)
    if len(full) > len(html_to_text(ld.get("description"))):
        ld = {**ld, "description": full}
    return format_jobposting(ld)


def parse_salary(html: str) -> dict | None:
    return generic.parse_salary(html)


def parse_work_mode(html: str) -> str | None:
    return generic.parse_work_mode(html)
