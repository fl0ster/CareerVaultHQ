"""Matching a job's technologies against the work history.

``technology_key`` / ``dedupe_technologies`` live in the shared
``careervault_jobparse.text.technologies`` (re-exported here). Technology names: one
comparison key per technology, without any technology list.

``technology_key`` only applies spelling rules that hold for any technology: case,
spacing and punctuation are ignored, a trailing version number is dropped and a ``.js`` /
``JS`` suffix is optional. So "React.js", "ReactJS", "react-js" and "React" share a key,
as do "Java 17" and "Java", but spellings that are genuinely different words ("Postgres"
vs "PostgreSQL", "k8s" vs "Kubernetes") stay apart. The extraction prompt asks the model
for each technology's usual name, which merges most of those on the job side.

A job's ``JobParseResult.technologies`` (each entry carries its ``key``) is checked
against ``WorkHistoryEntry.tech`` with plain set operations::

    from app.services.technologies import match_technologies

    match = match_technologies(parsed.technologies, [e.tech for e in work_history])
    match.matched, match.missing
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from careervault_jobparse.text.technologies import dedupe_technologies, technology_key

__all__ = ["TechnologyMatch", "dedupe_technologies", "match_technologies", "technology_key"]


@dataclass(frozen=True)
class TechnologyMatch:
    matched: list[str]
    """Names of the job's technologies the candidate has used."""
    missing: list[str]
    """Names of the job's technologies absent from the work history."""

    @property
    def ratio(self) -> float | None:
        total = len(self.matched) + len(self.missing)
        return len(self.matched) / total if total else None


def match_technologies(job_technologies: Iterable[dict] | None, history_tech: Iterable[Iterable[str]]) -> TechnologyMatch:
    """Compare ``JobParseResult.technologies`` with the ``tech`` lists of the work history
    entries, by key."""
    known = {technology_key(name) for tech in history_tech for name in tech}
    matched: list[str] = []
    missing: list[str] = []
    for item in job_technologies or []:
        key = item.get("key") or technology_key(item.get("name", ""))
        (matched if key in known else missing).append(item.get("name") or key)
    return TechnologyMatch(matched, missing)
