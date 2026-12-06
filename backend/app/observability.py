"""Error reports to Sentry, for the managed service (docs/managed-aws.md).

Off unless ``SENTRY_DSN`` is set and ``sentry-sdk`` is installed (the ``observability``
extra). The Raspberry Pi image has neither.

**Sent:**
- unhandled exceptions in API requests and RQ jobs;
- log records at ERROR, which includes browser errors, since
  ``app.api.routes.client_errors`` logs them there.

**Not sent:**
- request bodies, query strings, cookies and auth headers;
- local variables, which may hold CV text;
- who the user is.

A hashed tenant tag lets an issue be counted per user without saying who.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from app.config import Settings, get_settings
from app.tenancy import current_tenant

log = logging.getLogger(__name__)

_PRIVATE_HEADERS = frozenset({"cookie", "authorization", "x-forwarded-for", "x-real-ip"})

DATA_COLLECTION: dict[str, Any] = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "denylist", "terms": sorted(_PRIVATE_HEADERS)}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "gen_ai": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
}
"""What sentry-sdk 3 may collect: no user, cookies, bodies, query strings, SQL parameters, job arguments or
local variables. ``scrub`` drops the same again, whatever an integration adds."""


def tenant_tag(tenant: str) -> str:
    """A stable pseudonym for ``tenant``: tells issues of one user from another's, not who."""
    return hashlib.sha256(tenant.encode()).hexdigest()[:12]


def scrub(event: dict[str, Any], hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sentry's ``before_send``: drop what could identify the user or carry their data, and
    tag the (hashed) tenant."""
    request = event.get("request")
    if isinstance(request, dict):
        for key in ("cookies", "data", "query_string", "env"):
            request.pop(key, None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {k: v for k, v in headers.items() if k.lower() not in _PRIVATE_HEADERS}
    event.pop("user", None)
    tags = event.get("tags")
    event["tags"] = {**(tags if isinstance(tags, dict) else {}), "tenant": tenant_tag(current_tenant.get())}
    return event


def init_sentry(component: str, settings: Settings | None = None) -> bool:
    """Start reporting errors for ``component`` (``api`` or ``worker``); whether it did."""
    settings = settings or get_settings()
    if not settings.sentry_dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.logging import LoggingIntegration
        from sentry_sdk.integrations.rq import RqIntegration
    except ImportError:
        log.warning("SENTRY_DSN is set but sentry-sdk is not installed (the observability extra): errors are not reported")
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.app_version,
        data_collection=DATA_COLLECTION,
        max_request_body_size="never",
        traces_sample_rate=0.0,
        integrations=[LoggingIntegration(level=logging.INFO, event_level=logging.ERROR), RqIntegration()],
        before_send=scrub,
    )
    sentry_sdk.set_tag("component", component)
    log.info("Reporting errors to Sentry (%s, release %s)", settings.sentry_environment, settings.app_version)
    return True
