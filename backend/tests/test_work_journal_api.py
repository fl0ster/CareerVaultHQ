"""``/api/work-history/{role_id}/journal``: logging notes, queuing their regeneration on the
worker and reading what was built from them."""

import json
from datetime import date, timedelta

import httpx
import pytest

from app.config import Settings, get_settings
from app.main import app
from app.models import WorkHistoryEntry, WorkJournalEntry
from app.services.openrouter import OpenRouterService
from app.tasks.work_history import journal as journal_task
from tests.conftest import work_history_entry

BASE = "/api/work-history"
TODAY = date.today()


@pytest.fixture
def llm(client, monkeypatch):
    """An API key for the routes and a mocked OpenRouter for the worker task: every generated
    text scores ``state["noul"]`` on the truthfulness check (faithful by default) unless
    ``state["status"]`` fails the calls. ``state["calls"]`` has the kinds of the calls made;
    quick-log suggestions reply with ``state["suggestions"]``."""
    state = {"calls": [], "status": 200, "noul": 0.9, "suggestions": ["Shipped the API", "Reviewed pull requests"]}

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": {"message": "boom"}})
        if request.url.path.endswith("/decisions"):
            state["calls"].append("faithful")
            return httpx.Response(
                200, json={"id": "d", "model": "jev", "answers": {"is_faithful": {"type": "noul", "noul": state["noul"]}}}
            )
        if "most recent work log entries" in body["messages"][-1]["content"]:
            state["calls"].append("suggestions")
            content = json.dumps({"suggestions": state["suggestions"]})
        elif "work-journal notes" in body["messages"][-1]["content"]:
            state["calls"].append("month")
            content = json.dumps({"summary": "Shipped the API.", "accomplishments": ["Shipped the API"], "tech": ["Python"]})
        else:
            state["calls"].append("context")
            content = "Built the API in Python."
        return httpx.Response(
            200, json={"id": "c", "model": "m", "choices": [{"message": {"role": "assistant", "content": content}}]}
        )

    keyed = app.dependency_overrides[get_settings]().model_copy(update={"openrouter_api_key": "sk-test"})
    app.dependency_overrides[get_settings] = lambda: keyed
    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    monkeypatch.setattr(
        journal_task,
        "OpenRouterService",
        lambda session, *_a, **_k: OpenRouterService(session, settings, transport=httpx.MockTransport(handle)),
    )
    return state


def _run_refresh(fake_queue, role_id: int) -> None:
    """What the worker does with the queued job: run it, then the job is finished."""
    job = fake_queue.fetch_job(journal_task.refresh_job_id(role_id))
    assert job is not None
    journal_task.refresh_work_journal(role_id)
    job.delete()


def _role(client, **fields) -> dict:
    payload = {"kind": "job", "date_start": "2024-01-01", "employer": "Acme", "role": "Engineer", "tech": []}
    response = client.post(BASE, json=payload | fields)
    assert response.status_code == 201, response.text
    return response.json()


def test_log_read_edit_and_delete_notes(client):
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"

    first = client.post(url, json={"body": "  Wrote the importer in Python.  "})
    assert first.status_code == 201, first.text
    assert first.json()["body"] == "Wrote the importer in Python."
    assert first.json()["logged_on"] == TODAY.isoformat()
    earlier = (TODAY - timedelta(days=40)).isoformat()
    second = client.post(url, json={"body": "Reviewed the schema.", "logged_on": earlier}).json()

    journal = client.get(url).json()
    assert [e["id"] for e in journal["entries"]] == [first.json()["id"], second["id"]]
    assert len(journal["months"]) == 2
    assert all(m["stale"] and m["summary"] is None for m in journal["months"])
    assert journal["months"][0]["month"] > journal["months"][1]["month"]
    assert journal["stale"] and journal["journal_context"] is None and journal["warnings"] == []

    edited = client.patch(f"{url}/{second['id']}", json={"body": "Reviewed the DB schema."})
    assert edited.status_code == 200 and edited.json()["body"] == "Reviewed the DB schema."

    assert client.delete(f"{url}/{second['id']}").status_code == 204
    assert [e["id"] for e in client.get(url).json()["entries"]] == [first.json()["id"]]
    assert client.delete(f"{url}/{second['id']}").status_code == 404


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        ({"body": "   "}, "empty"),
        ({"body": "x", "logged_on": (TODAY + timedelta(days=1)).isoformat()}, "future"),
        ({"body": "x", "logged_on": "2023-12-31"}, "within the position"),
    ],
)
def test_invalid_notes_are_rejected(client, payload, detail):
    role = _role(client)
    response = client.post(f"{BASE}/{role['id']}/journal", json=payload)
    assert response.status_code == 422 and detail in response.text


def test_only_positions_have_a_journal(client):
    degree = _role(client, kind="education", employer="Uni", role="MSc")
    assert client.get(f"{BASE}/{degree['id']}/journal").status_code == 422
    assert client.get(f"{BASE}/9999/journal").status_code == 404


def test_a_note_of_another_role_is_not_found(client):
    one, other = _role(client), _role(client, employer="Other")
    note = client.post(f"{BASE}/{one['id']}/journal", json={"body": "Mine"}).json()
    assert client.patch(f"{BASE}/{other['id']}/journal/{note['id']}", json={"body": "x"}).status_code == 404


def test_deleting_the_role_deletes_its_journal(client, db_session):
    role = _role(client)
    client.post(f"{BASE}/{role['id']}/journal", json={"body": "Note"})
    assert client.delete(f"{BASE}/{role['id']}").status_code == 204
    assert db_session.query(WorkJournalEntry).count() == 0


def test_changing_a_note_queues_the_refresh(client, llm, monkeypatch):
    queued = []
    monkeypatch.setattr(
        "app.api.routes.work_journal.enqueue_journal_refresh", lambda queue, role_id, settings: queued.append(role_id)
    )
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"
    note = client.post(url, json={"body": "Shipped the API in Python."}).json()
    client.patch(f"{url}/{note['id']}", json={"body": "Shipped the API in Go."})
    assert client.delete(f"{url}/{note['id']}").status_code == 204
    # Deleting the only note leaves nothing to regenerate (no summaries were built yet).
    assert queued == [role["id"]] * 2
    assert llm["calls"] == []


def test_refresh_is_queued_on_the_worker_once_and_fills_the_journal(client, llm, fake_queue):
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"
    client.post(url, json={"body": "Shipped the API in Python."})

    queued = client.post(f"{url}/refresh")
    assert queued.status_code == 202, queued.text
    assert queued.json()["refreshing"] and queued.json()["stale"]
    # No LLM call in the request: the work waits on the queue, once per position.
    assert llm["calls"] == []
    assert client.post(f"{url}/refresh").status_code == 202
    assert fake_queue.job_ids == [journal_task.refresh_job_id(role["id"])]
    assert client.get(url).json()["refreshing"]

    _run_refresh(fake_queue, role["id"])
    assert llm["calls"] == ["month", "faithful", "context", "suggestions"]

    journal = client.get(url).json()
    assert not journal["refreshing"] and not journal["stale"] and journal["warnings"] == []
    month = journal["months"][0]
    assert month["month"] == TODAY.replace(day=1).isoformat() and not month["stale"]
    assert (month["summary"], month["accomplishments"], month["tech"]) == (
        "Shipped the API.",
        ["Shipped the API"],
        ["Python"],
    )
    assert journal["journal_context"] == "Built the API in Python."
    assert not journal["context_overridden"]

    # Nothing stale: asking again queues nothing.
    assert not client.post(f"{url}/refresh").json()["refreshing"]
    assert fake_queue.job_ids == []

    entry = work_history_entry(client, role["id"])
    assert entry["journal_context"] == "Built the API in Python." and entry["journal_tech"] == ["Python"]
    assert not entry["context"]
    assert entry["journal_count"] == 1 and not entry["journal_overdue"]
    assert entry["journal_suggestions"] == ["Shipped the API", "Reviewed pull requests"]
    assert entry["journal_recent_days"] == [TODAY.isoformat()]


def test_the_warnings_of_the_last_refresh_are_kept(client, llm, fake_queue):
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"
    client.post(url, json={"body": "Note"})
    llm["status"] = 500
    client.post(f"{url}/refresh")
    _run_refresh(fake_queue, role["id"])

    journal = client.get(url).json()
    assert journal["stale"] and not journal["refreshing"]
    assert len(journal["warnings"]) == 2 and "could not be summarised" in journal["warnings"][0]
    assert "suggestions could not be drafted" in journal["warnings"][1]

    # A new refresh starts without the old warnings.
    llm["status"] = 200
    assert client.post(f"{url}/refresh").json()["warnings"] == []
    _run_refresh(fake_queue, role["id"])
    assert client.get(url).json()["warnings"] == []


def test_a_month_that_failed_the_truthfulness_check_is_not_requeued_until_its_notes_change(client, llm, fake_queue):
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"
    client.post(url, json={"body": "Shipped the API in Python."})
    llm["noul"] = 0.1
    client.post(f"{url}/refresh")
    _run_refresh(fake_queue, role["id"])

    journal = client.get(url).json()
    month = journal["months"][0]
    assert month["failed"] and not month["stale"] and month["summary"] is None
    assert not journal["stale"] and not journal["refreshing"]
    assert len(journal["warnings"]) == 1 and "until that month's notes change" in journal["warnings"][0]

    # Opening the journal again: nothing is queued and the warning stays.
    llm["calls"].clear()
    again = client.post(f"{url}/refresh").json()
    assert not again["refreshing"] and again["warnings"] == journal["warnings"]
    assert fake_queue.job_ids == [] and llm["calls"] == []

    # A new note in that month: stale again, queued, and summarised once it passes.
    client.post(url, json={"body": "Fixed the API's pagination."})
    month = client.get(url).json()["months"][0]
    assert month["stale"] and not month["failed"]
    llm["noul"] = 0.9
    assert client.post(f"{url}/refresh").json()["refreshing"]
    _run_refresh(fake_queue, role["id"])
    journal = client.get(url).json()
    assert journal["months"][0]["summary"] == "Shipped the API." and not journal["months"][0]["failed"]
    assert journal["warnings"] == []


def test_refresh_without_an_api_key_is_503(client, fake_queue):
    role = _role(client)
    client.post(f"{BASE}/{role['id']}/journal", json={"body": "Note"})
    assert client.post(f"{BASE}/{role['id']}/journal/refresh").status_code == 503
    assert fake_queue.job_ids == []


def test_the_worker_reports_a_missing_api_key(client, monkeypatch):
    role = _role(client)
    client.post(f"{BASE}/{role['id']}/journal", json={"body": "Note"})
    unkeyed = Settings(openrouter_api_key="", cors_origins=[])
    monkeypatch.setattr(journal_task, "OpenRouterService", lambda session: OpenRouterService(session, unkeyed))
    assert journal_task.refresh_work_journal(role["id"])["warnings"] == [
        journal_task.UNAVAILABLE.format("OPENROUTER_API_KEY is not set")
    ]
    assert client.get(f"{BASE}/{role['id']}/journal").json()["warnings"] == [
        journal_task.UNAVAILABLE.format("OPENROUTER_API_KEY is not set")
    ]


def test_overdue_positions_in_the_list_and_the_menu(client):
    role = _role(client)
    ended = _role(client, employer="Old", date_end="2024-06-30")
    assert client.get("/api/nav/counts").json()["journal_overdue"] == 0  # just added

    # A note added today but dated eight days ago does not count as this week's update.
    eight_days_ago = (TODAY - timedelta(days=8)).isoformat()
    client.post(f"{BASE}/{role['id']}/journal", json={"body": "Backfilled", "logged_on": eight_days_ago})

    entries = {e["id"]: e for e in client.get(BASE).json()}
    assert entries[role["id"]]["journal_overdue"]
    assert entries[role["id"]]["last_journal_on"] == eight_days_ago
    assert not entries[ended["id"]]["journal_overdue"] and entries[ended["id"]]["journal_count"] == 0
    assert client.get("/api/nav/counts").json()["journal_overdue"] == 1

    client.post(f"{BASE}/{role['id']}/journal", json={"body": "Fresh note"})
    assert work_history_entry(client, role["id"])["last_journal_on"] == TODAY.isoformat()
    assert client.get("/api/nav/counts").json()["journal_overdue"] == 0


def test_new_notes_queue_new_suggestions_and_a_bad_reply_is_not_retried(client, llm, fake_queue):
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"
    client.post(url, json={"body": "Shipped the API in Python."})
    _run_refresh(fake_queue, role["id"])
    assert work_history_entry(client, role["id"])["journal_suggestions"] == ["Shipped the API", "Reviewed pull requests"]

    # A new note queues the refresh, which redrafts the pills last.
    llm["calls"].clear()
    llm["suggestions"] = "not a list"
    client.post(url, json={"body": "Reviewed pull requests."})
    assert fake_queue.job_ids == [journal_task.refresh_job_id(role["id"])]
    _run_refresh(fake_queue, role["id"])
    assert llm["calls"][-1] == "suggestions"
    assert work_history_entry(client, role["id"])["journal_suggestions"] == []

    # The malformed reply is not retried until the notes change.
    assert not client.post(f"{url}/refresh").json()["refreshing"]
    assert fake_queue.job_ids == []


def test_the_dashboard_refresh_drafts_missing_suggestions(client, llm, fake_queue, db_session):
    role = _role(client)
    url = f"{BASE}/{role['id']}/journal"
    client.post(url, json={"body": "Shipped the API in Python."})
    _run_refresh(fake_queue, role["id"])
    # Notes from before the suggestions existed: only the pills are stale.
    entry = db_session.get(WorkHistoryEntry, role["id"])
    entry.journal_suggestions = entry.journal_suggestions_hash = None
    db_session.commit()
    assert not client.get(url).json()["stale"]

    llm["calls"].clear()
    assert client.post(f"{url}/refresh").json()["refreshing"]
    _run_refresh(fake_queue, role["id"])
    assert llm["calls"] == ["suggestions"]
    assert work_history_entry(client, role["id"])["journal_suggestions"]


def test_recent_days_cover_the_last_week_of_current_positions(client):
    role = _role(client)
    ended = _role(client, employer="Old", date_end="2024-06-30")
    for days in (0, 0, 2, 6, 7):
        day = (TODAY - timedelta(days=days)).isoformat()
        client.post(f"{BASE}/{role['id']}/journal", json={"body": f"Note {days}", "logged_on": day})
    client.post(f"{BASE}/{ended['id']}/journal", json={"body": "Old note", "logged_on": "2024-06-01"})

    entries = {e["id"]: e for e in client.get(BASE).json()}
    assert entries[role["id"]]["journal_recent_days"] == [(TODAY - timedelta(days=d)).isoformat() for d in (6, 2, 0)]
    assert entries[ended["id"]]["journal_recent_days"] == []
