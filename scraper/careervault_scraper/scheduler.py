"""The scrape loop: runs inside the API process as an asyncio task (no Redis, no worker).

Every ``tick_seconds`` it syncs the source rows, runs every source whose ``next_scrape_at``
has come (one at a time, in a thread) and prunes old postings. A source without a plan is
planned one interval after its last run (at once if it never ran), plus a random delay of
up to ``jitter_ratio`` of the interval so sources do not all fire together. "Run now"
flags the source (``sources.run_requested``) for the next pass, enabled or not, and wakes
the loop. Disabled sources are not scheduled; a source's own ``interval_seconds`` (config
page) overrides the default. Each pass reads the settings the config page overrides.

On AWS Lambda there is no loop: a schedule invokes the tick function, which makes one pass
within a time budget (``tick(deadline=...)``), and "run now" invokes it too. On Postgres a
pass holds an advisory lock, so two Lambdas never scrape at once.
"""

from __future__ import annotations

import asyncio
import logging
import random
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from careervault_scraper.catalog import runnable_sources, sync_sources
from careervault_scraper.config import Settings, get_settings
from careervault_scraper.feed import prune
from careervault_scraper.overrides import effective_settings
from careervault_scraper.pipeline import run_source
from careervault_scraper.store import Source, aware

log = logging.getLogger(__name__)

PASS_LOCK = 0x5C4A9E01
"""Postgres advisory lock held by a scrape pass."""


class Scheduler:
    def __init__(
        self,
        sessions: Callable[[], Session],
        settings: Settings | None = None,
        rng: random.Random | None = None,
        on_request: Callable[[str], None] | None = None,
    ) -> None:
        self.sessions = sessions
        self.base_settings = settings or get_settings()
        self.settings = self.base_settings
        """The settings of the current pass: the environment's plus the config page's."""
        self.rng = rng or random.Random()
        self.on_request = on_request
        """Called after "run now" (the api Lambda invokes the tick function)."""
        self._lock = threading.Lock()
        self._wake: asyncio.Event | None = None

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

    def tick(self, now: datetime | None = None, deadline: float | None = None) -> dict[str, str]:
        """One pass: ``{source key: "planned" | "ran" | "waiting" | "deferred"}``. With
        ``deadline`` (``time.monotonic()``), no source starts after it: those left are
        ``deferred`` to the next pass. A pass already running, in this process or (Postgres)
        anywhere, makes this one return ``{}``."""
        if not self._lock.acquire(blocking=False):
            return {}
        try:
            with self.sessions() as lock:
                if lock.get_bind().dialect.name == "postgresql":
                    # Held until this session ends, after the pass.
                    if not lock.execute(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": PASS_LOCK}).scalar():
                        log.info("Another scrape pass is running")
                        return {}
                return self._tick(now or datetime.now(UTC), deadline)
        finally:
            self._lock.release()

    def _out_of_time(self, deadline: float | None) -> bool:
        return deadline is not None and time.monotonic() >= deadline

    def _run(self, session: Session, row: Source, forced: bool) -> None:
        if forced:
            row.run_requested = False  # a request made while it runs counts again
            session.commit()
        run_source(session, row.key)
        if row.enabled:
            interval = self.interval_for(row)
            row.next_scrape_at = datetime.now(UTC) + interval + self._jitter(interval)
        else:
            row.next_scrape_at = None

    def _tick(self, now: datetime, deadline: float | None) -> dict[str, str]:
        actions: dict[str, str] = {}
        with self.sessions() as session:
            self.settings = effective_settings(session, self.base_settings)
            sync_sources(session)
            rows = {row.key: row for row in runnable_sources(session)}
            for row in self._requested(session):  # "run now", also of a disabled source
                rows.setdefault(row.key, row)
            for row in sorted(rows.values(), key=lambda r: r.key):
                next_at = aware(row.next_scrape_at)
                due = row.run_requested or (next_at is not None and now >= next_at)
                if due and self._out_of_time(deadline):
                    actions[row.key] = "deferred"
                elif due:
                    self._run(session, row, row.run_requested)
                    actions[row.key] = "ran"
                elif next_at is None:
                    row.next_scrape_at = self.plan(row, now)
                    actions[row.key] = "planned"
                else:
                    actions[row.key] = "waiting"
                session.commit()
            # "Run now" requested during the pass (on Lambda, the pass in progress kept the
            # invocation that came with it from running).
            for row in self._requested(session):
                if self._out_of_time(deadline):
                    actions[row.key] = "deferred"
                    break
                self._run(session, row, True)
                actions[row.key] = "ran"
                session.commit()
            pruned = prune(session, self.settings.retention_days)
            if pruned:
                log.info("Pruned %d postings older than %d days", pruned, self.settings.retention_days)
        return actions

    def _requested(self, session: Session) -> list[Source]:
        session.expire_all()
        return list(
            session.scalars(
                select(Source).where(Source.run_requested.is_(True), Source.module_error.is_(None)).order_by(Source.key)
            )
        )

    def request_run(self, key: str) -> None:
        """Run ``key`` on the next pass (even when it is disabled) and wake the loop."""
        with self.sessions() as session:
            session.execute(update(Source).where(Source.key == key).values(run_requested=True))
            session.commit()
        if self.on_request is not None:
            self.on_request(key)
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
