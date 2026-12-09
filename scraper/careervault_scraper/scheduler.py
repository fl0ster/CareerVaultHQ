"""The scrape loop: runs inside the API process as an asyncio task (no Redis, no worker).

Every ``tick_seconds`` it syncs the source rows, runs every source whose ``next_scrape_at``
has come (one at a time, in a thread) and reports every source it planned or ran (all of
them on the first pass) to the job repository. A source without a plan is
planned one interval after its last run (at once if it never ran), plus a random delay of
up to ``jitter_ratio`` of the interval so sources do not all fire together. "Run now"
queues the source for the next pass (enabled or not) and wakes the loop. Disabled sources are
not scheduled; a source's own ``interval_seconds`` (config page) overrides the default.
"""

from __future__ import annotations

import asyncio
import logging
import random
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from careervault_scraper import repository
from careervault_scraper.catalog import list_sources, runnable_sources, sync_sources
from careervault_scraper.config import Settings, get_settings
from careervault_scraper.pipeline import run_source
from careervault_scraper.store import Source, aware

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(
        self,
        sessions: Callable[[], Session],
        settings: Settings | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.sessions = sessions
        self.settings = settings or get_settings()
        self.rng = rng or random.Random()
        self._lock = threading.Lock()
        self._forced: set[str] = set()
        """Sources to run on the next pass regardless of their plan ("run now")."""
        self._forced_lock = threading.Lock()
        self._wake: asyncio.Event | None = None
        self._reported_all = False

    def interval_for(self, row: Source) -> timedelta:
        """The source's own interval (config page), else ``SCRAPER_INTERVAL_SECONDS``."""
        return timedelta(seconds=row.interval_seconds or self.settings.interval_seconds)

    def _jitter(self, interval: timedelta) -> timedelta:
        return interval * self.rng.uniform(0, max(self.settings.jitter_ratio, 0))

    def plan(self, row: Source, now: datetime) -> datetime:
        interval = self.interval_for(row)
        last_run = aware(row.last_run_at)
        base = now if last_run is None else max(now, last_run + interval)
        return base + self._jitter(interval)

    def tick(self, now: datetime | None = None) -> dict[str, str]:
        """One pass: ``{source key: "planned" | "ran" | "waiting"}``. Thread-safe: a pass
        already running makes this one return ``{}``."""
        if not self._lock.acquire(blocking=False):
            return {}
        try:
            return self._tick(now or datetime.now(UTC))
        finally:
            self._lock.release()

    def _tick(self, now: datetime) -> dict[str, str]:
        actions: dict[str, str] = {}
        with self.sessions() as session:
            sync_sources(session)
            with self._forced_lock:
                forced, self._forced = self._forced, set()
            rows = {row.key: row for row in runnable_sources(session)}
            for key in forced - rows.keys():  # "run now" of a disabled source
                row = session.get(Source, key)
                if row is not None and row.module_error is None:
                    rows[key] = row
            for row in sorted(rows.values(), key=lambda r: r.key):
                next_at = aware(row.next_scrape_at)
                if row.key in forced:
                    run_source(session, row.key)
                    if row.enabled:
                        interval = self.interval_for(row)
                        row.next_scrape_at = datetime.now(UTC) + interval + self._jitter(interval)
                    else:
                        row.next_scrape_at = None
                    actions[row.key] = "ran"
                elif next_at is None:
                    row.next_scrape_at = self.plan(row, now)
                    actions[row.key] = "planned"
                elif now < next_at:
                    actions[row.key] = "waiting"
                else:
                    run_source(session, row.key)
                    interval = self.interval_for(row)
                    row.next_scrape_at = datetime.now(UTC) + interval + self._jitter(interval)
                    actions[row.key] = "ran"
                session.commit()
                if actions[row.key] != "waiting":
                    repository.get_client().try_report(row)
            if not self._reported_all:
                for row in list_sources(session):
                    if row.key not in actions or actions[row.key] == "waiting":
                        repository.get_client().try_report(row)
                self._reported_all = True
        return actions

    def request_run(self, key: str) -> None:
        """Run ``key`` on the next pass (even when it is disabled) and wake the loop."""
        with self._forced_lock:
            self._forced.add(key)
        if self._wake is not None:
            self._wake.set()

    async def run_forever(self) -> None:
        self._wake = asyncio.Event()
        while True:
            try:
                await asyncio.to_thread(self.tick)
            except Exception:  # noqa: BLE001 - keep the loop alive
                log.exception("Scheduler tick failed")
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self.settings.tick_seconds)
            except TimeoutError:
                pass
            self._wake.clear()
