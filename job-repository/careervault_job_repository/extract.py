"""``POST /v1/extract``: parse one job page from a user-supplied URL.

The source module owning the URL's domain (``DOMAINS``) parses it; ``generic`` (JSON-LD
JobPosting, common containers, cleaned body text) fills whatever that leaves empty, or
everything for unknown domains. The page is fetched through ``safe_fetch`` (SSRF guard).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType
from typing import Any
from urllib.parse import urlparse

from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import WORK_MODES, work_mode_from_text
from careervault_jobsources import generic
from careervault_jobsources.parse import role_category_of
from careervault_jobsources.sources import get_available_sources, load_source

log = logging.getLogger(__name__)

MIN_DESCRIPTION_CHARS = 100


def _domain_modules() -> list[tuple[tuple[str, ...], ModuleType]]:
    mods = []
    for key in get_available_sources():
        try:
            mod = load_source(key)
        except Exception:  # noqa: BLE001 - a broken source must not break extraction
            log.exception("could not import source %r", key)
            continue
        domains = getattr(mod, "DOMAINS", None)
        if domains and (hasattr(mod, "parse_description") or hasattr(mod, "fetch_description")):
            mods.append((tuple(d.lower() for d in domains), mod))
    return mods


def find_source(url: str) -> ModuleType | None:
    """The source module whose ``DOMAINS`` owns ``url`` (longest suffix match)."""
    host = urlparse(url).netloc.lower().split(":")[0].removeprefix("www.")
    best, best_len = None, 0
    for domains, mod in _domain_modules():
        for d in domains:
            if (host == d or host.endswith("." + d)) and len(d) > best_len:
                best, best_len = mod, len(d)
    return best


@dataclass(frozen=True)
class ExtractedJob:
    title: str
    company: str
    description: str
    salary: dict[str, Any] | None
    work_mode: str | None
    role_category: str
    """One of ``careervault_jobparse.text.role_category.ROLE_CATEGORIES``."""
    role_category_raw: str
    """The board's own category label (``""`` when the page states none)."""
    source: str | None
    """``NAME`` of the source module owning the domain; ``None`` for unknown domains."""


def _call(module: ModuleType, hook: str, arg: str) -> Any:
    fn = getattr(module, hook, None)
    if fn is None:
        return None
    try:
        value = fn(arg)
    except Exception:  # noqa: BLE001 - a parser bug falls back to the generic parser
        log.exception("%s.%s failed", module.__name__, hook)
        return None
    return value.strip() if isinstance(value, str) else value


def extract_job(url: str, fetch_html: Callable[[str], str]) -> ExtractedJob:
    """Fetch and parse ``url``; raises whatever ``fetch_html`` raises."""
    module = find_source(url)
    html = fetch_html(url)
    values: dict[str, Any] = {"title": "", "company": "", "description": ""}
    if module is not None:
        values["description"] = _call(module, "fetch_description", url) or ""
        for name in values:
            if not values[name]:
                values[name] = _call(module, f"parse_{name}", html) or ""
    if len(values["description"]) < MIN_DESCRIPTION_CHARS:
        values["description"] = _call(generic, "parse_description", html) or values["description"]
    for name in ("title", "company"):
        if not values[name]:
            values[name] = _call(generic, f"parse_{name}", html) or ""
    salary = (module and _call(module, "parse_salary", html)) or _call(generic, "parse_salary", html)
    salary = salary or salary_from_text(values["description"])
    mode = (module and _call(module, "parse_work_mode", html)) or _call(generic, "parse_work_mode", html)
    mode = mode or work_mode_from_text(values["description"])
    category, category_raw = role_category_of(module or generic, html, values["title"])
    return ExtractedJob(
        role_category=category,
        role_category_raw=category_raw,
        source=getattr(module, "NAME", None) if module is not None else None,
        salary=salary or None,
        work_mode=mode if mode in WORK_MODES else None,
        **values,
    )
