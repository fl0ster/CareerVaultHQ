"""Job-board sources: one plugin module per board.

Adding a source
---------------
Drop a ``<key>.py`` file (``key`` must not start with ``_``) either into this package
(built in, needs an image rebuild) or into ``JOB_SOURCES_DIR`` (default ``/sources``,
mounted into the container: a restart is enough). A drop-in file with the same key as a
built-in one replaces it, so a broken source can be patched without a new image.

The scraper (``scraper/``) calls ``fetch_jobs`` / ``fetch_page`` and pushes the raw pages;
the job repository (``job-repository/``) calls the ``parse_*`` hooks on them. Mount a
drop-in into both, or the repository falls back to ``careervault_jobsources.generic``.

Each module must expose:

- ``NAME: str`` - human readable source name
- ``URL: str`` - listing page that is scraped
- ``fetch_jobs() -> list[dict]`` - returns dicts with ``link``
- ``parse_title(html) -> str`` - job title of a job page
- ``parse_company(html) -> str`` - hiring company of a job page
- ``parse_description(html) -> str`` - plain-text description of a job page

Optional:

- ``DOMAINS: tuple[str, ...]`` - hostnames (suffix match) the module owns, used by
  ``POST /v1/extract``
- ``fetch_page(url) -> str`` - the page the ``parse_*`` hooks get for a listed link,
  when fetching the link itself is not best (a bot wall, or an API that says more):
  e.g. ``_helpers.jobposting_page`` built from API data. ``""`` (or raising) leaves
  the link unfetched, so it is retried on the next run. Scrapes only: ``POST
  /v1/extract`` always fetches the user's URL through ``safe_fetch``
- ``JOB_PAGE_DELAY: float`` - seconds the pipeline waits between two job-page fetches
  (default ``careervault_scraper.pipeline.PAGE_DELAY``); ``0`` when ``fetch_page`` needs
  no pacing. A page answered with HTTP 429 (``fetch.RateLimited``, or an
  ``httpx.HTTPStatusError`` raised by ``fetch_page``) stops the run's page fetching
- ``fetch_description(url) -> str`` - when an API is better than HTML (``POST
  /v1/extract`` only)
- ``parse_salary(html) -> dict | None`` - see ``careervault_jobparse.text.salary``; without
  it the description is scanned
- ``parse_work_mode(html) -> str | None`` - ``"remote"``, ``"hybrid"`` or ``"office"``; without
  it the description is scanned
- ``parse_board_category(html) -> str`` - the board's **own** category label of the job, as
  the page states it (e.g. ``"Grafika i animacja"``). Never one of our categories: the label
  is always translated by ``careervault_jobparse.text.role_category.role_category_for``.
  Without it the page's JSON-LD ``occupationalCategory`` is used, and the title decides
  when there is no label
- ``ROLE_CATEGORY_ALIASES: dict[str, str]`` - board label -> our role category, only for
  labels whose wording misleads the keyword rules (e.g. ``{"Kreatywne": "creative"}``)

Helpers for modules: ``careervault_jobsources.fetch`` (``HEADERS``, ``FETCH_TIMEOUT``) and
``careervault_jobsources.sources._helpers``. Each ``parse_<field>`` hook gets the same page,
so pick fields out of the page data with the cached helpers there instead of parsing the
page again in every hook: ``script_json(html, script_id)`` (e.g. Angular's
``serverApp-state``), ``next_data_props(html)`` (Next.js ``__NEXT_DATA__``),
``rsc_payload(html)`` / ``rsc_object`` (Next.js RSC) and ``jsonld_jobposting(html)``.
They decode a page once; treat what they return as read-only.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import pkgutil
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

REQUIRED_ATTRS = ("NAME", "URL")
"""Module-level string constants every source must define."""

REQUIRED_HOOKS = ("fetch_jobs", "parse_title", "parse_company", "parse_description")
"""Module-level callables every source must define."""

EXTRA_PACKAGE = "careervault_extra_sources"
"""``sys.modules`` prefix of the drop-in modules."""


@dataclass(frozen=True)
class SourceInfo:
    """What discovery found out about one source module."""

    key: str
    name: str
    """``NAME`` of the module (falls back to ``key`` when the module is broken)."""
    url: str | None
    error: str | None = None
    """Import error or contract violations; ``None`` when the module is usable."""


def _extra_dir() -> Path | None:
    path = Path(os.environ.get("JOB_SOURCES_DIR", "/sources"))
    return path if path.is_dir() else None


def _extra_files() -> dict[str, Path]:
    directory = _extra_dir()
    if directory is None:
        return {}
    return {p.stem: p for p in sorted(directory.glob("*.py")) if not p.stem.startswith("_")}


def get_available_sources() -> list[str]:
    """Keys of every source: the built-in modules and the drop-in files (sorted)."""
    builtin = {m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_")}
    return sorted(builtin | _extra_files().keys())


def _import_file(key: str, path: Path) -> ModuleType:
    name = f"{EXTRA_PACKAGE}.{key}"
    mtime = path.stat().st_mtime_ns
    cached = sys.modules.get(name)
    if cached is not None and getattr(cached, "__file__", None) == str(path) and getattr(cached, "_mtime", None) == mtime:
        return cached
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    module._mtime = mtime  # reloaded when the file changes
    return module


def load_source(key: str) -> ModuleType:
    """The module of source ``key`` (a drop-in file wins over a built-in module)."""
    extra = _extra_files()
    if key in extra:
        return _import_file(key, extra[key])
    if key not in get_available_sources():
        raise ValueError(f"unknown scrape source: {key!r}")
    return importlib.import_module(f"{__name__}.{key}")


def validate_source(module: ModuleType) -> list[str]:
    """Contract violations of ``module`` (empty when it is a valid source)."""
    problems: list[str] = []
    for attr in REQUIRED_ATTRS:
        value = getattr(module, attr, None)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"missing {attr}")
    for hook in REQUIRED_HOOKS:
        if not callable(getattr(module, hook, None)):
            problems.append(f"missing {hook}()")
    return problems


def discover_sources() -> list[SourceInfo]:
    """Import every source module and describe it, never raising: a module that fails to
    import or violates the contract is reported with ``error`` set."""
    infos: list[SourceInfo] = []
    for key in get_available_sources():
        try:
            module = load_source(key)
        except Exception as exc:  # noqa: BLE001 - a broken file must not hide the others
            infos.append(SourceInfo(key=key, name=key, url=None, error=f"{type(exc).__name__}: {exc}"))
            continue
        problems = validate_source(module)
        name = getattr(module, "NAME", None)
        url = getattr(module, "URL", None)
        infos.append(
            SourceInfo(
                key=key,
                name=name if isinstance(name, str) and name.strip() else key,
                url=url if isinstance(url, str) and url.strip() else None,
                error="; ".join(problems) or None,
            )
        )
    return infos
