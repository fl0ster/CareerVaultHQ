"""Response shapes of ``GET /api/dashboard/stats``, built by ``app.services.dashboard``."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

FlowKind = Literal["stage", "drop", "rejected", "pending", "accepted"]


class FlowNode(BaseModel):
    id: str
    label: str
    column: int
    """0 = relevant jobs; each stage of the search (applied, interview round 1, 2, ...) one
    column further right."""
    kind: FlowKind
    """``stage``: the search continues from it; the others are where flows end — ``drop``
    (filtered out, passed on, closed), ``rejected``, ``pending`` (still waiting) or
    ``accepted``."""


class FlowLink(BaseModel):
    source: str
    target: str
    value: int


class Flow(BaseModel):
    """Sankey graph of the search: every relevant job flows from left to right until it stops.
    Nodes and links without anything flowing through them are left out."""

    nodes: list[FlowNode]
    links: list[FlowLink]


class DayCount(BaseModel):
    day: date
    """UTC day."""
    evaluated: int
    """Jobs first evaluated that day (re-scoring against a newer profile does not count again)."""
    relevant: int
    """Of those, the ones whose newest evaluation makes them relevant (score, work mode and
    location), whatever was decided about them since."""


class UpcomingRound(BaseModel):
    application_id: int
    event_id: int
    """The planned round itself, whose Prepare view it opens."""
    job_title: str | None
    company: str | None
    title: str
    """Kind of round ("Technical", ...); empty when not named."""
    round: int
    """1-based round number."""
    scheduled_at: datetime
    date_only: bool = False
    """Only the day of ``scheduled_at`` is known."""


class DashboardStats(BaseModel):
    flow: Flow
    jobs_inbox: int
    active: int
    """Applications whose current state is not final: the four counts below, plus any in a custom status."""
    to_apply: int
    """Applications shortlisted but not applied to yet."""
    awaiting_reply: int
    """Applications sent, with nothing heard back yet."""
    interviews: int
    """Applications currently in the interview stage."""
    offers: int
    """Applications currently holding an offer."""
    responded: int
    """Applied applications that heard back (interview, rejection or offer)."""
    applied: int
    daily_jobs: list[DayCount]
    """New jobs evaluated per day, and how many were relevant, oldest first."""
    upcoming: list[UpcomingRound]
    """Scheduled interview rounds from now on, soonest first."""
