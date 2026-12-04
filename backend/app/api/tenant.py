"""Which tenant an API request is for (see ``app.tenancy``).

Self-hosted (``Settings.multitenant`` off) every request is the ``default`` tenant and the
header is ignored. In the managed service the auth gateway in front of the app sets
``X-Tenant-ID`` (and strips any the client sent): the app trusts it and rejects requests
without one.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.config import Settings, get_settings
from app.db import session_factory
from app.models import Tenant
from app.tenancy import TENANT_HEADER, TENANT_ID, current_tenant

_registered: set[str] = set()
"""Tenants this process already knows are in the ``tenants`` table."""


async def use_tenant(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """Router dependency. Async on purpose: a sync dependency runs in a worker thread on a
    copy of the context, so the tenant it set would never reach the endpoint."""
    if not settings.multitenant:
        return
    tenant = request.headers.get(TENANT_HEADER, "")
    if not TENANT_ID.fullmatch(tenant):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"missing or invalid {TENANT_HEADER} header")
    current_tenant.set(tenant)
    if tenant not in _registered:
        await run_in_threadpool(_register, tenant)
        _registered.add(tenant)


def _register(tenant: str) -> None:
    """Add ``tenant`` to ``tenants``, so the scheduler runs its periodic jobs too."""
    with session_factory()() as session:
        if session.get(Tenant, tenant) is None:
            session.add(Tenant(id=tenant))
            try:
                session.commit()
            except IntegrityError:  # another process registered it first
                session.rollback()
