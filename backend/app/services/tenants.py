"""The managed service's accounts, for the operator (there is no admin UI)::

    python -m app.services.tenants list
    python -m app.services.tenants set-plan <username> <free|unlimited>

``list`` shows each account's plan, sign-up date, last visit and AI spend this month.
Row-level security hides each tenant's rows from every other tenant, so the spend is read as
each tenant in turn.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db import session_factory
from app.models import ActivityDay, Tenant, User
from app.services import llm_budget
from app.tenancy import tenant_context


@dataclass(frozen=True, slots=True)
class TenantSummary:
    username: str
    tenant_id: str
    plan: str
    created_at: datetime
    last_visit: date | None
    month_spend: float


def tenant_ids() -> list[str]:
    """Every account's tenant, oldest first."""
    with session_factory()() as session:
        return list(session.scalars(select(Tenant.id).order_by(Tenant.created_at, Tenant.id)))


def as_each_tenant(ids: list[str]) -> Iterator[tuple[str, Session]]:
    """A session per tenant, opened as that tenant, so row-level security lets its rows through."""
    for tenant_id in ids:
        with tenant_context(tenant_id), session_factory()() as session:
            yield tenant_id, session


def summaries(now: datetime | None = None) -> list[TenantSummary]:
    with session_factory()() as session:
        rows = session.execute(
            select(User.username, Tenant.id, Tenant.plan, Tenant.created_at, func.max(ActivityDay.day))
            .join(Tenant, User.tenant_id == Tenant.id)
            .outerjoin(ActivityDay, ActivityDay.tenant_id == Tenant.id)
            .group_by(User.username, Tenant.id, Tenant.plan, Tenant.created_at)
            .order_by(Tenant.created_at, User.username)
        ).all()
    spend = {tenant_id: llm_budget.month_spend(s, now) for tenant_id, s in as_each_tenant([row[1] for row in rows])}
    return [
        TenantSummary(
            username=username,
            tenant_id=tenant_id,
            plan=plan,
            created_at=created_at,
            last_visit=last_visit,
            month_spend=spend[tenant_id],
        )
        for username, tenant_id, plan, created_at, last_visit in rows
    ]


def set_plan(session: Session, username: str, plan: str) -> None:
    """Put ``username``'s tenant on ``plan`` (committed)."""
    if plan not in llm_budget.PLANS:
        raise ValueError(f"unknown plan {plan!r}: use one of {', '.join(llm_budget.PLANS)}")
    tenant_id = session.scalar(select(User.tenant_id).where(User.username == username.strip().lower()))
    if tenant_id is None:
        raise LookupError(f"no user named {username!r}")
    session.execute(update(Tenant).where(Tenant.id == tenant_id).values(plan=plan))
    session.commit()


USAGE = "usage: python -m app.services.tenants list | set-plan <username> <free|unlimited>"


def main(argv: list[str]) -> int:
    from app.db import init_db

    if argv == ["list"]:
        init_db()
        print(f"{'username':<24} {'plan':<10} {'signed up':<11} {'last visit':<11} {'AI this month':>13}")
        for t in summaries():
            last = t.last_visit.isoformat() if t.last_visit else "-"
            print(f"{t.username:<24} {t.plan:<10} {t.created_at:%Y-%m-%d}  {last:<11} {t.month_spend:>12.4f}$")
        return 0
    if len(argv) == 3 and argv[0] == "set-plan":
        init_db()
        with session_factory()() as session:
            try:
                set_plan(session, argv[1], argv[2])
            except (ValueError, LookupError) as exc:
                print(exc, file=sys.stderr)
                return 1
        print(f"{argv[1]} is now on the {argv[2]} plan")
        return 0
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
