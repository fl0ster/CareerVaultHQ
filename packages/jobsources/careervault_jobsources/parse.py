"""Parsing one job page with a source module's ``parse_*`` hooks (and the shared text
fallbacks for salary, work mode and role category)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType
from typing import Any

from careervault_jobparse.text.role_category import role_category_for
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import WORK_MODES, work_mode_from_text

from careervault_jobsources import generic

log = logging.getLogger(__name__)

FIELDS = ("title", "company", "description")
"""Fields every source parses with its ``parse_<field>(html)`` hook."""


@dataclass
class ParsedPage:
    title: str = ""
    company: str = ""
    description: str = ""
    salary: dict[str, Any] | None = None
    work_mode: str | None = None
    role_category: str | None = None
    """One of ``careervault_jobparse.text.role_category.ROLE_CATEGORIES`` (set for every parsed page)."""
    role_category_raw: str = ""
    """The board's own category label, before translation (``""`` when the page states none)."""
    error: str | None = None


def _optional(module: ModuleType, hook: str, html: str, fallback: Callable[[], Any]) -> Any:
    """``module.<hook>(html)`` when defined and it finds something, else ``fallback()``;
    a failing parser yields ``None`` instead of failing the posting."""
    parser = getattr(module, hook, None)
    try:
        if parser is not None and html:
            value = parser(html)
            if value:
                return value
        return fallback()
    except Exception:  # noqa: BLE001 - optional fields must not fail the parse
        log.exception("%s failed", hook)
        return None


def parse_page(module: ModuleType, html: str) -> ParsedPage:
    """Every field of a job page, parsed with the source's hooks. A page that cannot be
    parsed (a required hook raising) comes back with ``error`` set."""
    page = ParsedPage()
    try:
        for name in FIELDS:
            setattr(page, name, (getattr(module, f"parse_{name}")(html) or "").strip())
    except Exception as exc:  # noqa: BLE001 - one broken page must not stop the run
        log.exception("Parsing a page failed")
        return ParsedPage(error=f"{type(exc).__name__}: {exc}")
    page.salary = _optional(module, "parse_salary", html, lambda: salary_from_text(page.description)) or None
    mode = _optional(module, "parse_work_mode", html, lambda: work_mode_from_text(page.description))
    if mode is not None and mode not in WORK_MODES:
        log.warning("Unknown work mode %r", mode)
        mode = None
    page.work_mode = mode
    page.role_category, page.role_category_raw = role_category_of(module, html, page.title)
    return page


def board_category(module: ModuleType, html: str) -> str:
    """The board's own category label of a job page: the source's ``parse_board_category``
    hook, else the generic one (JSON-LD ``occupationalCategory``); ``""`` when neither finds one."""

    def from_generic() -> str:
        return generic.parse_board_category(html) if module is not generic else ""

    label = _optional(module, "parse_board_category", html, from_generic)
    return label.strip() if isinstance(label, str) else ""


def role_category_of(module: ModuleType, html: str, title: str | None) -> tuple[str, str]:
    """``(our role category, the board's label)`` of a job page. The board's label is always
    translated by ``role_category_for`` (with the source's ``ROLE_CATEGORY_ALIASES``), so a
    source never sets one of our categories itself."""
    label = board_category(module, html)
    aliases = getattr(module, "ROLE_CATEGORY_ALIASES", None)
    return role_category_for(label, title, aliases if isinstance(aliases, dict) else None), label
