"""Is a newer release of a self-hosted install available? (``GET /api/version``)

Compares ``Settings.app_version`` (baked into the image by CI) with the latest GitHub Release
of ``Settings.update_repo``. The answer is cached in memory, so GitHub is asked at most every
``CHECK_INTERVAL`` (``RETRY_INTERVAL`` after a failure). Never asked in multitenant mode, with
``UPDATE_CHECK=false``, or when this build is not a release (``dev``, ``sha-*``).
"""

from __future__ import annotations

import logging
import re
import threading
import time

import httpx
from pydantic import BaseModel

from app.config import Settings

logger = logging.getLogger(__name__)

CHECK_INTERVAL = 6 * 3600
RETRY_INTERVAL = 3600
TIMEOUT = 5.0

_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


class UpdateInfo(BaseModel):
    current: str
    latest: str | None = None
    update_available: bool = False
    release_url: str | None = None


class LatestRelease(BaseModel):
    version: str
    url: str


def parse_version(value: str | None) -> tuple[int, int, int] | None:
    match = _SEMVER.match((value or "").strip())
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


_lock = threading.Lock()
_cache: dict[str, tuple[float, LatestRelease | None]] = {}


def fetch_latest_release(repo: str) -> LatestRelease | None:
    """The newest published release of ``repo`` on GitHub, ``None`` if it cannot be read."""
    try:
        response = httpx.get(
            f"https://api.github.com/repos/{repo}/releases/latest",
            headers={"Accept": "application/vnd.github+json"},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        body = response.json()
        return LatestRelease(version=str(body["tag_name"]).lstrip("v"), url=str(body["html_url"]))
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        logger.info("Update check failed: %s", exc)
        return None


def _latest_cached(repo: str) -> LatestRelease | None:
    now = time.monotonic()
    with _lock:
        hit = _cache.get(repo)
        if hit is not None and hit[0] > now:
            return hit[1]
    latest = fetch_latest_release(repo)
    with _lock:
        _cache[repo] = (now + (CHECK_INTERVAL if latest else RETRY_INTERVAL), latest)
    return latest


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def get_update_info(settings: Settings) -> UpdateInfo:
    info = UpdateInfo(current=settings.app_version)
    current = parse_version(settings.app_version)
    if settings.multitenant or not settings.update_check or current is None:
        return info
    latest = _latest_cached(settings.update_repo)
    newest = parse_version(latest.version) if latest else None
    if latest is None or newest is None:
        return info
    return UpdateInfo(
        current=settings.app_version,
        latest=latest.version,
        update_available=newest > current,
        release_url=latest.url,
    )
