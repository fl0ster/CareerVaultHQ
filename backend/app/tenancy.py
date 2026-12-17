"""Tenant isolation: every per-user table has a ``tenant_id`` (``TenantMixin``).

The current tenant is a context variable: the API sets it to the signed-in user's tenant
(``app.api.auth``), RQ jobs carry it in their meta (``app.queue``), the scheduler ticks each
tenant in turn (``app.scheduler.scheduler``). An install has one account, so everything is
the ``default`` tenant; the plumbing lets several accounts share one database.

Every ORM select, update and delete is filtered to the current tenant (``do_orm_execute``
below), and new rows get it as their ``tenant_id``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import String, event
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, mapped_column, with_loader_criteria

DEFAULT_TENANT = "default"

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
