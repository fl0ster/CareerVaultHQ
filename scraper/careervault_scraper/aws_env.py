"""Settings of the scraper's Lambdas from AWS SSM Parameter Store (docs/managed-aws.md).

The same loader as the app's ``app.aws_env``; it is copied because the scraper is a package
of its own. With ``PICA_SSM_PATH`` set (several paths: comma-separated), every parameter under
it becomes an environment variable named by the last part of its name, unless that variable
is already set. The value ``NONE`` means empty. Then, without a ``SCRAPER_DB``, the database
URL is built from ``DB_HOST`` and ``SCRAPER_DB_PASSWORD``: the role and database ``scraper``,
TLS required, and up to 30 s to connect, which covers a paused Aurora resuming.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, MutableMapping
from typing import Any
from urllib.parse import quote

log = logging.getLogger(__name__)

EMPTY = "NONE"


def database_url(host: str, name: str, user: str, password: str, port: str = "5432") -> str:
    return (
        f"postgresql+psycopg://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}/{quote(name, safe='')}"
        "?sslmode=require&connect_timeout=30"
    )


def load(environ: MutableMapping[str, str] | None = None, client_factory: Callable[[], Any] | None = None) -> list[str]:
    """Fill ``environ`` from SSM; the names it set."""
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
            pages = client.get_paginator("get_parameters_by_path").paginate(Path=path, Recursive=True, WithDecryption=True)
            for page in pages:
                for parameter in page["Parameters"]:
                    name = parameter["Name"].rsplit("/", 1)[-1]
                    if name and name not in environ:
                        environ[name] = "" if parameter["Value"] == EMPTY else parameter["Value"]
                        set_names.append(name)
        log.info("Loaded %d setting(s) from SSM %s", len(set_names), ", ".join(paths))
    if not environ.get("SCRAPER_DB") and environ.get("DB_HOST"):
        environ["SCRAPER_DB"] = database_url(
            environ["DB_HOST"],
            environ.get("SCRAPER_DB_NAME", "scraper"),
            environ.get("SCRAPER_DB_USER", "scraper"),
            environ.get("SCRAPER_DB_PASSWORD", ""),
            environ.get("DB_PORT", "5432"),
        )
        set_names.append("SCRAPER_DB")
    return set_names
