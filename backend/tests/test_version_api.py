"""``GET /api/version``: a self-hosted install learns that a newer release exists."""

import pytest

from app.config import get_settings
from app.main import app
from app.services import updates
from app.services.updates import LatestRelease, parse_version

URL = "/api/version"
RELEASE_URL = "https://github.com/o/r/releases/tag/v1.3.0"


@pytest.fixture
def github(monkeypatch):
    """Stands in for GitHub: ``calls`` counts requests, ``latest`` is the answer."""
    state = {"calls": 0, "latest": LatestRelease(version="1.3.0", url=RELEASE_URL)}

    def fake(repo):
        state["calls"] += 1
        return state["latest"]

    monkeypatch.setattr(updates, "fetch_latest_release", fake)
    updates.clear_cache()
    yield state
    updates.clear_cache()


def use_settings(**update) -> None:
    settings = app.dependency_overrides[get_settings]().model_copy(update=update)
    app.dependency_overrides[get_settings] = lambda: settings


def test_newer_release_is_offered(client, github):
    use_settings(app_version="1.2.3")
    assert client.get(URL).json() == {
        "current": "1.2.3",
        "latest": "1.3.0",
        "update_available": True,
        "release_url": RELEASE_URL,
    }
    client.get(URL)
    assert github["calls"] == 1  # cached


def test_same_version_is_up_to_date(client, github):
    use_settings(app_version="1.3.0")
    assert client.get(URL).json()["update_available"] is False


def test_github_failure_means_no_update(client, github):
    github["latest"] = None
    use_settings(app_version="1.2.3")
    body = client.get(URL).json()
    assert body["update_available"] is False
    assert body["latest"] is None


@pytest.mark.parametrize("value", ["dev", "sha-abc1234"])
def test_unreleased_build_never_asks(client, github, value):
    use_settings(app_version=value)
    assert client.get(URL).json()["update_available"] is False
    assert github["calls"] == 0


def test_opt_out_never_asks(client, github):
    use_settings(app_version="1.2.3", update_check=False)
    assert client.get(URL).json()["update_available"] is False
    assert github["calls"] == 0


def test_disabled_in_multitenant_mode(client, github):
    use_settings(app_version="1.2.3", multitenant=True)
    assert client.get(URL).status_code == 404
    assert github["calls"] == 0


def test_parse_version():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("1.10.0") > parse_version("1.9.9")
    assert parse_version("main") is None
