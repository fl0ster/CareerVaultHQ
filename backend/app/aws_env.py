"""Configuration of the serverless managed service from AWS SSM Parameter Store.

The Lambdas get their plain settings as environment variables from Terraform. The secrets
(the OpenRouter key, the database password, the invite code ...) are SecureStrings that the
operator writes with the AWS CLI, so they never enter Terraform's state or the repository
(docs/managed-aws.md). With ``PICA_SSM_PATH`` set, ``load()`` runs once, when ``app.main`` is
imported (a Lambda's cold start). It copies every parameter under that path into the
environment, named by the last part of its name, and never overrides a variable that is
already set. The value ``NONE`` means empty (SSM has no empty values). Then, without a
``DATABASE_URL``, it builds one from ``DB_HOST``, ``DB_NAME``, ``DB_USER`` and
``APP_DB_PASSWORD``. The connection requires TLS and waits up to 30 s, because a paused
Aurora takes about 15 s to resume.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterable, MutableMapping
from typing import Any
from urllib.parse import quote

log = logging.getLogger(__name__)

EMPTY = "NONE"
CONNECT_TIMEOUT = 30


def _parameters(client: Any, path: str) -> Iterable[dict[str, str]]:
    paginator = client.get_paginator("get_parameters_by_path")
    for page in paginator.paginate(Path=path, Recursive=True, WithDecryption=True):
        yield from page["Parameters"]


def database_url(
    host: str, name: str, user: str, password: str, *, port: str = "5432", timeout: int = CONNECT_TIMEOUT
) -> str:
    return (
        f"postgresql+psycopg://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}/{quote(name, safe='')}"
        f"?sslmode=require&connect_timeout={timeout}"
    )


def load(environ: MutableMapping[str, str] | None = None, client_factory: Callable[[], Any] | None = None) -> list[str]:
    """Fill ``environ`` from the parameters under ``PICA_SSM_PATH``; the names it set."""
    environ = os.environ if environ is None else environ
    paths = [p.strip().rstrip("/") + "/" for p in environ.get("PICA_SSM_PATH", "").split(",") if p.strip()]
    set_names: list[str] = []
    if paths:
        if client_factory is None:
            import boto3  # the "aws" extra

            def client_factory():
                return boto3.client("ssm")

        client = client_factory()
        for path in paths:
            for parameter in _parameters(client, path):
                name = parameter["Name"].rsplit("/", 1)[-1]
                if name and name not in environ:
                    environ[name] = "" if parameter["Value"] == EMPTY else parameter["Value"]
                    set_names.append(name)
        log.info("Loaded %d setting(s) from SSM %s", len(set_names), ", ".join(paths))
    if not environ.get("DATABASE_URL") and environ.get("DB_HOST"):
        environ["DATABASE_URL"] = database_url(
            environ["DB_HOST"],
            environ.get("DB_NAME", "careervault"),
            environ.get("DB_USER", "careervault"),
            environ.get("APP_DB_PASSWORD", ""),
            port=environ.get("DB_PORT", "5432"),
        )
        set_names.append("DATABASE_URL")
    return set_names
