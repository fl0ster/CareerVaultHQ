"""``POST /_lambda/event``: the events of the serverless managed service that aren't HTTP
requests (docs/managed-aws.md).

The Lambda Web Adapter hands them to the app as this request (``AWS_LWA_PASS_THROUGH_PATH``).
Only the worker and admin functions register the route (``LAMBDA_ROLE``). Neither has a URL,
so nothing from the internet reaches it.

* **worker**: SQS messages (``{"Records": [...]}``), one job each (``app.lambda_jobs``).
  Failures are reported per message, so SQS delivers again only the ones that didn't run.
* **admin**: an action, invoked by the deploy workflow or by the operator
  (``aws lambda invoke --payload '{"action": ...}'``):

  - ``bootstrap``: create (or update) the database roles ``careervault`` and ``scraper`` and
    their databases. It connects as the master user, from the RDS-managed secret. The roles
    are ordinary, not superusers and not ``BYPASSRLS``, as in ``scripts/postgres-init.sh``.
    The passwords come from SSM and are set again on every run.
  - ``migrate``: bring the app's database to the latest revision (``app.db.init_db``).
  - ``kpis``: the KPI report (``app.services.kpis``).
  - ``tenants``: ``{"args": ["list"]}`` or ``{"args": ["set-plan", <username>, <plan>]}``.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from fastapi import APIRouter, Body, HTTPException, status

from app.config import get_settings

log = logging.getLogger(__name__)

router = APIRouter()

ROLES = (
    # role, its password's variable, its database
    ("careervault", "APP_DB_PASSWORD", "careervault"),
    ("scraper", "SCRAPER_DB_PASSWORD", "scraper"),
)


@router.post("/_lambda/event", include_in_schema=False)
def lambda_event(event: dict[str, Any] = Body(...)) -> dict[str, Any]:  # noqa: B008
    role = get_settings().lambda_role
    if "Records" in event:
        if role != "worker":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "only the worker runs jobs")
        return _run_records(event["Records"])
    if role != "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "only the admin function takes actions")
    action = event.get("action")
    if action == "bootstrap":
        return bootstrap()
    if action == "migrate":
        from app.db import init_db

        init_db()
        return {"migrated": True}
    if action == "kpis":
        from app.queue import get_queue
        from app.services import kpis

        snapshot = kpis.snapshot(get_queue())
        return {"kpis": snapshot, "report": kpis.report(snapshot)}
    if action == "tenants":
        return _tenants(event.get("args") or [])
    raise HTTPException(status.HTTP_400_BAD_REQUEST, f"unknown action: {action!r}")


def _run_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    from app.lambda_jobs import run_message

    failures = []
    for record in records:
        try:
            run_message(json.loads(record["body"]))
        except Exception:
            log.exception("SQS message %s could not be handled", record.get("messageId"))
            failures.append({"itemIdentifier": record.get("messageId")})
    return {"batchItemFailures": failures}


def _tenants(args: list[str]) -> dict[str, Any]:
    from app.db import session_factory
    from app.services import tenants

    if args == ["list"]:
        return {
            "tenants": [
                {
                    "username": t.username,
                    "plan": t.plan,
                    "signed_up": t.created_at.isoformat(),
                    "last_visit": t.last_visit.isoformat() if t.last_visit else None,
                    "ai_this_month_usd": round(t.month_spend, 4),
                }
                for t in tenants.summaries()
            ]
        }
    if len(args) == 3 and args[0] == "set-plan":
        with session_factory()() as session:
            try:
                tenants.set_plan(session, args[1], args[2])
            except (ValueError, LookupError) as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        return {"username": args[1], "plan": args[2]}
    raise HTTPException(status.HTTP_400_BAD_REQUEST, tenants.USAGE)


def _master_credentials(secret_client: Any = None) -> tuple[str, str]:
    arn = os.environ.get("MASTER_SECRET_ARN", "")
    if not arn:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "MASTER_SECRET_ARN is not set")
    if secret_client is None:
        import boto3  # the "aws" extra

        secret_client = boto3.client("secretsmanager")
    secret = json.loads(secret_client.get_secret_value(SecretId=arn)["SecretString"])
    return secret["username"], secret["password"]


def bootstrap(secret_client: Any = None, admin_url: str | None = None) -> dict[str, Any]:
    """Create or update the roles and databases in ``ROLES``; what it did."""
    from psycopg import sql
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    from app.aws_env import database_url

    if admin_url is None:
        user, password = _master_credentials(secret_client)
        admin_url = database_url(os.environ["DB_HOST"], "postgres", user, password, port=os.environ.get("DB_PORT", "5432"))
    missing = [variable for _, variable, _ in ROLES if not os.environ.get(variable)]
    if missing:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"not set: {', '.join(missing)}")
    done: list[str] = []
    engine = create_engine(admin_url, poolclass=NullPool, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            cursor = connection.connection.cursor()
            for role, variable, database in ROLES:
                password = os.environ[variable]
                cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
                if cursor.fetchone():
                    # Only the password: naming SUPERUSER or BYPASSRLS at all needs those attributes.
                    statement = "ALTER ROLE {} WITH LOGIN PASSWORD {}"
                    done.append(f"updated role {role}")
                else:
                    statement = "CREATE ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE"
                    done.append(f"created role {role}")
                cursor.execute(sql.SQL(statement).format(sql.Identifier(role), sql.Literal(password)))
                # Owning a database needs membership of its owner (PostgreSQL 16).
                cursor.execute(sql.SQL("GRANT {} TO CURRENT_USER").format(sql.Identifier(role)))
                cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
                if not cursor.fetchone():
                    cursor.execute(
                        sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(database), sql.Identifier(role))
                    )
                    done.append(f"created database {database}")
                # Each role reaches its own database only.
                cursor.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
    finally:
        engine.dispose()
    log.info("Bootstrap: %s", "; ".join(done))
    return {"done": done}
