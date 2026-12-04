"""Tenant isolation: every per-user table has a ``tenant_id`` (``TenantMixin``).

The current tenant is a context variable: the API sets it from the trusted ``X-Tenant-ID``
header when ``Settings.multitenant`` is on (``app.api.tenant``), RQ jobs carry it in their
meta (``app.queue``), the scheduler ticks each tenant in turn. Self-hosted (the default),
everything is the ``default`` tenant.

Two layers keep tenants apart:

* every ORM select, update and delete is filtered to the current tenant (``do_orm_execute``
  below), and new rows get it as their ``tenant_id``;
* on Postgres, row-level security (migration ``0004``) enforces the same in the database,
  from ``app.tenant_id``, which each transaction sets (``after_begin`` below).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import String, event, text
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, mapped_column, with_loader_criteria

DEFAULT_TENANT = "default"
TENANT_HEADER = "X-Tenant-ID"
TENANT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
"""Valid tenant ids (also safe in RQ job ids)."""

current_tenant: ContextVar[str] = ContextVar("current_tenant", default=DEFAULT_TENANT)


@contextmanager
def tenant_context(tenant: str) -> Iterator[None]:
    """Run the block as ``tenant``."""
    token = current_tenant.set(tenant)
    try:
        yield
    finally:
        current_tenant.reset(token)


def tenant_job_id(base: str) -> str:
    """Per-tenant id of a fixed RQ job id (the default tenant keeps the plain one)."""
    tenant = current_tenant.get()
    return base if tenant == DEFAULT_TENANT else f"{base}__{tenant}"  # RQ ids allow no ":"


class TenantMixin:
    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), index=True)


@event.listens_for(Session, "do_orm_execute")
def _only_current_tenant(state: ORMExecuteState) -> None:
    if state.is_select or state.is_update or state.is_delete:
        # A local, not current_tenant.get() in the lambda: SQLAlchemy caches the lambda's SQL
        # and only tracks the values it closes over.
        tenant = current_tenant.get()
        state.statement = state.statement.options(
            with_loader_criteria(TenantMixin, lambda cls: cls.tenant_id == tenant, include_aliases=True)
        )


@event.listens_for(Session, "after_begin")
def _set_rls_tenant(session: Session, transaction, connection) -> None:
    if connection.dialect.name == "postgresql":
        # Transaction-local (true): a pooled connection never carries a tenant over.
        connection.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": current_tenant.get()})
