"""The scrape loop: runs inside the API process as an asyncio task (no Redis, no worker).

Every ``tick_seconds`` it syncs the source rows, runs every source whose ``next_scrape_at``
has come (one at a time, in a thread) and prunes old postings. A source without a plan is
planned one interval after its last run (at once if it never ran), plus a random delay of
up to ``jitter_ratio`` of the interval so sources do not all fire together. "Run now"
clears the plan to "due now" and wakes the loop.
"""

from __future__ import annotations

import asyncio
import logging
import random
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from careervault_scraper.catalog import runnable_sources, sync_sources
from careervault_scraper.config import Settings, get_settings
from careervault_scraper.feed import prune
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
        self._wake: asyncio.Event | None = None

    @property
    def interval(self) -> timedelta:
        return timedelta(seconds=self.settings.interval_seconds)

    def _jitter(self) -> timedelta:
        return self.interval * self.rng.uniform(0, max(self.settings.jitter_ratio, 0))

    def plan(self, row: Source, now: datetime) -> datetime:
        last_run = aware(row.last_run_at)
        base = now if last_run is None else max(now, last_run + self.interval)
        return base + self._jitter()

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
            for row in runnable_sources(session):
                next_at = aware(row.next_scrape_at)
                if next_at is None:
                    row.next_scrape_at = self.plan(row, now)
                    actions[row.key] = "planned"
                elif now < next_at:
                    actions[row.key] = "waiting"
                else:
                    run_source(session, row.key)
                    row.next_scrape_at = datetime.now(UTC) + self.interval + self._jitter()
                    actions[row.key] = "ran"
                session.commit()
            pruned = prune(session, self.settings.retention_days)
            if pruned:
                log.info("Pruned %d postings older than %d days", pruned, self.settings.retention_days)
        return actions

    def request_run(self, key: str) -> None:
        """Make ``key`` due now and wake the loop."""
        with self.sessions() as session:
            row = session.get(Source, key)
            if row is not None:
                row.next_scrape_at = datetime.now(UTC)
                session.commit()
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
