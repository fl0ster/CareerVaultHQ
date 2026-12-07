"""Settings of the serverless deployment from SSM Parameter Store (``app.aws_env``)."""

from urllib.parse import unquote, urlsplit

from app import aws_env
from app.config import get_settings


class FakeSsm:
    def __init__(self, parameters: dict[str, str], page_size: int = 2) -> None:
        self.parameters = parameters
        self.page_size = page_size
        self.requests: list[dict] = []

    def get_paginator(self, name):
        assert name == "get_parameters_by_path"
        return self

    def paginate(self, **kwargs):
        self.requests.append(kwargs)
        found = [{"Name": n, "Value": v} for n, v in self.parameters.items() if n.startswith(kwargs["Path"])]
        for i in range(0, len(found), self.page_size):
            yield {"Parameters": found[i : i + self.page_size]}


def test_parameters_fill_unset_variables():
    ssm = FakeSsm(
        {
            "/pica/prod/app/OPENROUTER_API_KEY": "sk-or-1",
            "/pica/prod/app/SENTRY_DSN": "NONE",
            "/pica/prod/app/SIGNUP_INVITE_CODE": "from-ssm",
            "/pica/prod/scraper/SCRAPER_DB_PASSWORD": "not mine",
        }
    )
    environ = {"PICA_SSM_PATH": "/pica/prod/app", "SIGNUP_INVITE_CODE": "already set"}

    set_names = aws_env.load(environ, lambda: ssm)

    assert sorted(set_names) == ["OPENROUTER_API_KEY", "SENTRY_DSN"]
    assert environ["OPENROUTER_API_KEY"] == "sk-or-1"
    assert environ["SENTRY_DSN"] == ""  # SSM has no empty values
    assert environ["SIGNUP_INVITE_CODE"] == "already set"
    assert "SCRAPER_DB_PASSWORD" not in environ
    assert ssm.requests == [{"Path": "/pica/prod/app/", "Recursive": True, "WithDecryption": True}]


def test_several_paths():
    ssm = FakeSsm({"/pica/prod/app/A": "1", "/pica/prod/shared/B": "2"})
    environ = {"PICA_SSM_PATH": "/pica/prod/app/, /pica/prod/shared"}
    assert aws_env.load(environ, lambda: ssm) == ["A", "B"]


def test_the_database_url_is_built_from_its_parts():
    environ = {"DB_HOST": "pica.cluster-x.eu-central-1.rds.amazonaws.com", "APP_DB_PASSWORD": "p@ss/w:rd"}
    assert aws_env.load(environ) == ["DATABASE_URL"]
    url = urlsplit(environ["DATABASE_URL"])
    assert url.scheme == "postgresql+psycopg"
    assert (url.username, unquote(url.password)) == ("careervault", "p@ss/w:rd")
    assert (url.hostname, url.port, url.path) == ("pica.cluster-x.eu-central-1.rds.amazonaws.com", 5432, "/careervault")
    assert url.query == "sslmode=require&connect_timeout=30"


def test_a_database_url_that_is_set_wins():
    environ = {"DATABASE_URL": "sqlite:///x.db", "DB_HOST": "elsewhere"}
    assert aws_env.load(environ) == [] and environ["DATABASE_URL"] == "sqlite:///x.db"


def test_nothing_happens_off_lambda():
    environ: dict[str, str] = {}
    assert aws_env.load(environ, lambda: (_ for _ in ()).throw(AssertionError("no SSM call"))) == []
    assert environ == {}


def test_settings_load_from_ssm_with_a_path(monkeypatch):
    calls = []
    monkeypatch.setenv("PICA_SSM_PATH", "/pica/test/app")
    monkeypatch.setattr(aws_env, "load", lambda: calls.append(1))
    get_settings.cache_clear()
    get_settings()
    get_settings()
    assert calls == [1]  # once per process
