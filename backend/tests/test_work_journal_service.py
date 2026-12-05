"""``app.services.work_journal``: lazy, truthful summaries of a position's work journal."""

import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import event

from app.config import Settings
from app.models import WorkHistoryEntry, WorkJournalEntry, WorkJournalMonth
from app.services import work_journal
from app.services.candidate_profile import _work_history_payload
from app.services.openrouter import OpenRouterNotConfigured, OpenRouterService
from app.tasks.cv.generate import load_journal_roles, load_roles

MONTH_REPLY = {
    "summary": "Built the payments retry queue in Python.",
    "accomplishments": ["Shipped the retry queue", "  "],
    "tech": ["Python", "Kafka", "python"],
}
CONTEXT_REPLY = "Built the payments retry queue in Python and Redis."


@pytest.fixture
def llm(db_session):
    """OpenRouter mock. Month summaries reply with ``state["month"]``, role descriptions with
    ``state["context"]``; faithfulness answers pop from ``state["faithful"]`` (0.9 once empty).
    ``state["calls"]`` records ``(kind, prompt)``; ``state["status"]`` != 200 fails every call."""
    state = {"month": MONTH_REPLY, "context": CONTEXT_REPLY, "faithful": [], "calls": [], "status": 200}

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": {"message": "boom"}})
        if request.url.path.endswith("/decisions"):
            state["calls"].append(("faithful", body["state"]))
            noul = state["faithful"].pop(0) if state["faithful"] else 0.9
            return httpx.Response(
                200, json={"id": "d", "model": "jev", "answers": {"is_faithful": {"type": "noul", "noul": noul}}}
            )
        user = body["messages"][-1]["content"]
        kind = "month" if "work-journal notes" in user else "context"
        state["calls"].append((kind, user))
        reply = state[kind]
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(
            200, json={"id": "c", "model": "m", "choices": [{"message": {"role": "assistant", "content": content}}]}
        )

    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    state["service"] = OpenRouterService(db_session, settings, transport=httpx.MockTransport(handle))
    return state


def _role(db_session, **fields) -> WorkHistoryEntry:
    values = {"kind": "job", "date_start": date(2024, 1, 1), "employer": "Acme", "role": "Engineer", "tech": []}
    role = WorkHistoryEntry(**(values | fields))
    db_session.add(role)
    db_session.commit()
    return role


def _note(db_session, role, day: date, body: str) -> WorkJournalEntry:
    note = WorkJournalEntry(work_history_id=role.id, logged_on=day, body=body)
    db_session.add(note)
    db_session.commit()
    db_session.refresh(role)
    return note


def _kinds(llm) -> list[str]:
    return [kind for kind, _ in llm["calls"]]


def test_a_role_without_a_journal_is_never_stale(db_session):
    assert not work_journal.is_stale(_role(db_session))


def test_refresh_summarises_each_month_then_builds_the_description(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 10, 3), "Started the retry queue in Python with Kafka.")
    _note(db_session, role, date(2026, 11, 2), "Finished the retry queue; Python and Redis.")
    assert work_journal.stale_months(role) == [date(2026, 10, 1), date(2026, 11, 1)]

    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []

    assert _kinds(llm) == ["month", "faithful", "month", "faithful", "context"]
    october, november = sorted(role.journal_months, key=lambda m: m.month)
    assert october.summary == MONTH_REPLY["summary"]
    assert october.accomplishments == ["Shipped the retry queue"]
    assert october.tech == ["Python", "Kafka"]
    # "Kafka" is not in November's notes: a technology the notes do not name is dropped.
    assert november.tech == ["Python"]
    assert role.journal_context == CONTEXT_REPLY
    assert role.journal_tech == ["Python", "Kafka"]
    assert not work_journal.is_stale(role)
    # The month prompt carries the notes, dated.
    assert "- 2026-10-03: Started the retry queue" in llm["calls"][0][1]


def test_only_stale_months_are_regenerated(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 10, 3), "Python work.")
    _note(db_session, role, date(2026, 11, 2), "More Python work.")
    work_journal.refresh_journal(db_session, role, llm["service"])
    llm["calls"].clear()

    # Nothing changed: no call at all.
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert llm["calls"] == []

    _note(db_session, role, date(2026, 11, 20), "Python again.")
    assert work_journal.stale_months(role) == [date(2026, 11, 1)]
    llm["month"] = MONTH_REPLY | {"summary": "Different words."}
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert _kinds(llm) == ["month", "faithful", "context"]


def test_unchanged_summaries_keep_the_description(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    work_journal.refresh_journal(db_session, role, llm["service"])
    _note(db_session, role, date(2026, 11, 3), "More Python.")
    llm["calls"].clear()
    # Same month summary as before: the description is not rebuilt.
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert _kinds(llm) == ["month", "faithful"]


def test_an_unfaithful_summary_keeps_the_previous_one_until_the_notes_change(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    work_journal.refresh_journal(db_session, role, llm["service"])
    previous = role.journal_months[0].summary

    _note(db_session, role, date(2026, 11, 5), "Helped with a Python fix.")
    llm["calls"].clear()
    llm["month"] = MONTH_REPLY | {"summary": "Single-handedly cut costs by 90%."}
    llm["faithful"] = [0.1, 0.2]
    warnings = work_journal.refresh_journal(db_session, role, llm["service"])

    assert _kinds(llm) == ["month", "faithful", "month", "faithful"]
    assert warnings == [
        "No summary of November 2026 passed the truthfulness check; "
        "the previous one is kept until that month's notes change."
    ]
    assert role.journal_months[0].summary == previous

    # Nothing changed since the failure: not stale, and a refresh makes no call.
    assert not work_journal.is_stale(role)
    llm["calls"].clear()
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert llm["calls"] == []

    # A new note in that month: tried again, and a faithful summary clears the failure.
    _note(db_session, role, date(2026, 11, 9), "Fixed a Python bug.")
    assert work_journal.stale_months(role) == [date(2026, 11, 1)]
    llm["month"] = MONTH_REPLY | {"summary": "Fixed a bug in Python."}
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert role.journal_months[0].summary == "Fixed a bug in Python."
    assert role.journal_failed_months is None


def test_a_first_summary_that_fails_is_not_retried_until_the_notes_change(db_session, llm):
    role = _role(db_session)
    note = _note(db_session, role, date(2026, 11, 2), "Python work.")
    llm["faithful"] = [0.1, 0.1]
    warnings = work_journal.refresh_journal(db_session, role, llm["service"])

    assert warnings == [
        "No summary of November 2026 passed the truthfulness check; it stays unsummarised until that month's notes change."
    ]
    assert role.journal_months == []
    assert role.journal_failed_months == {"2026-11-01": work_journal.notes_hash([note])}
    assert not work_journal.is_stale(role)
    llm["calls"].clear()
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert llm["calls"] == []

    # Editing the note is a change: tried again.
    note.body = "Python work on the importer."
    db_session.commit()
    assert work_journal.is_stale(role)
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert role.journal_months[0].summary == MONTH_REPLY["summary"]
    assert role.journal_failed_months is None


def test_a_failed_month_does_not_hold_back_the_others(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 10, 2), "Python work.")
    llm["faithful"] = [0.1, 0.1]
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert role.journal_months == []

    _note(db_session, role, date(2026, 11, 2), "More Python work.")
    assert work_journal.stale_months(role) == [date(2026, 11, 1)]
    llm["calls"].clear()
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    # Only November is summarised; October keeps waiting for its notes to change.
    assert _kinds(llm) == ["month", "faithful", "context"]
    assert [m.month for m in role.journal_months] == [date(2026, 11, 1)]
    assert list(role.journal_failed_months) == ["2026-10-01"]


def test_a_failing_model_is_retried_next_time(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    llm["status"] = 500
    work_journal.refresh_journal(db_session, role, llm["service"])
    # Not a truthfulness failure: nothing is remembered and the month is still stale.
    assert role.journal_failed_months is None
    assert work_journal.is_stale(role)

    llm["status"] = 200
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert role.journal_months[0].summary == MONTH_REPLY["summary"]


def test_deleting_the_notes_of_a_failed_month_forgets_the_failure(db_session, llm):
    role = _role(db_session)
    failed = _note(db_session, role, date(2026, 10, 2), "Python work.")
    llm["faithful"] = [0.1, 0.1]
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert role.journal_failed_months is not None

    db_session.delete(failed)
    _note(db_session, role, date(2026, 11, 2), "More Python work.")
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert role.journal_failed_months is None


def test_an_unfaithful_retry_that_passes_is_used(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    llm["faithful"] = [0.1]
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert _kinds(llm) == ["month", "faithful", "month", "faithful", "context"]
    assert role.journal_months[0].summary == MONTH_REPLY["summary"]


def test_the_description_is_not_judged_again(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    # Only the month summary is checked; a low score afterwards would not matter.
    llm["faithful"] = [0.9, 0.1, 0.1]
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert _kinds(llm) == ["month", "faithful", "context"]
    assert role.journal_context == CONTEXT_REPLY and role.journal_failed_hash is None


def test_a_month_check_is_lenient(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    llm["faithful"] = [work_journal.FAITHFUL_THRESHOLD + 0.05]
    assert work_journal.refresh_journal(db_session, role, llm["service"]) == []
    assert role.journal_months[0].summary == MONTH_REPLY["summary"]


def test_a_failing_model_is_a_warning(db_session, llm):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    llm["status"] = 500
    warnings = work_journal.refresh_journal(db_session, role, llm["service"])
    assert len(warnings) == 1 and "November 2026 could not be summarised" in warnings[0]
    assert role.journal_months == []


def test_a_missing_api_key_raises(db_session):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    service = OpenRouterService(db_session, Settings(openrouter_api_key="", cors_origins=[]))
    with pytest.raises(OpenRouterNotConfigured):
        work_journal.refresh_journal(db_session, role, service)


def test_deleting_every_note_of_a_month_drops_its_summary(db_session, llm):
    role = _role(db_session)
    note = _note(db_session, role, date(2026, 11, 2), "Python work.")
    work_journal.refresh_journal(db_session, role, llm["service"])
    db_session.delete(note)
    db_session.commit()
    db_session.refresh(role)
    assert work_journal.is_stale(role)

    llm["calls"].clear()
    work_journal.refresh_journal(db_session, role, llm["service"])
    assert llm["calls"] == []
    assert role.journal_months == []
    assert (role.journal_context, role.journal_tech, role.journal_hash) == (None, None, None)


def test_aggregate_tech_puts_the_most_used_first():
    months = [
        WorkJournalMonth(month=date(2026, 9, 1), tech=["Go", "Docker"], source_hash="a"),
        WorkJournalMonth(month=date(2026, 10, 1), tech=["docker", "Python"], source_hash="b"),
        WorkJournalMonth(month=date(2026, 11, 1), tech=["Rust"], source_hash="c"),
    ]
    assert work_journal.aggregate_tech(months) == ["docker", "Rust", "Python", "Go"]


@pytest.mark.parametrize(
    ("name", "text", "found"),
    [("Go", "Going to the office", False), ("Go", "Wrote it in Go.", True), ("C++", "Some c++ code", True)],
)
def test_mentioned_matches_whole_words(name, text, found):
    assert work_journal.mentioned(name, text) is found


def test_the_users_own_context_and_tech_win(db_session):
    role = _role(db_session, context="My own words.", tech=["Java"], journal_context="Journal words.")
    role.journal_tech = ["Python"]
    assert (role.effective_context, role.effective_tech) == ("My own words.", ["Java"])
    role.context, role.tech = "  ", []
    assert (role.effective_context, role.effective_tech) == ("Journal words.", ["Python"])


def test_cv_and_profile_use_the_effective_values(db_session):
    _role(db_session, context="", journal_context="Journal words.", journal_tech=["Python"])
    _role(db_session, date_start=date(2020, 1, 1), date_end=date(2023, 12, 31), context="Mine.", tech=["Java"])

    roles = load_roles(db_session)
    assert [(r.context, r.tech) for r in roles] == [("Journal words.", ["Python"]), ("Mine.", ["Java"])]
    payload = _work_history_payload(db_session)
    assert [(p["context"], p["tech"]) for p in payload] == [("Journal words.", "Python"), ("Mine.", "Java")]


def test_overdue_current_positions(db_session):
    today = date.today()
    long_ago = datetime.now(UTC) - timedelta(days=30)
    fresh = _role(db_session, created_at=long_ago)
    _note(db_session, fresh, today - timedelta(days=6), "Within the week.")
    stale = _role(db_session, created_at=long_ago)
    _note(db_session, stale, today - timedelta(days=7), "A week ago.")
    # Saved just now, but dated ten days ago: the day it is dated counts.
    backfilled = _role(db_session, created_at=long_ago)
    _note(db_session, backfilled, today - timedelta(days=10), "Backfilled.")
    never = _role(db_session, created_at=datetime.now(UTC) - timedelta(days=8))
    _role(db_session, created_at=datetime.now(UTC) - timedelta(days=1))  # just added: not yet
    _role(db_session, created_at=long_ago, date_end=date(2025, 1, 1))  # ended
    _role(db_session, created_at=long_ago, date_start=today + timedelta(days=5))  # pending
    _role(db_session, kind="education", created_at=long_ago)

    assert sorted(work_journal.overdue_role_ids(db_session, today)) == sorted([stale.id, backfilled.id, never.id])
    assert work_journal.activity(db_session, [backfilled.id])[backfilled.id].last_on == today - timedelta(days=10)


def test_cv_generation_checks_every_journal_without_a_query_per_position(db_session, engine):
    for i in range(4):
        role = _role(db_session, employer=f"Employer {i}")
        _note(db_session, role, date(2026, 11, 2), f"Note {i}")
    db_session.expunge_all()

    roles = load_journal_roles(db_session)
    statements: list[str] = []
    listener = lambda *args: statements.append(args[2])  # noqa: E731 - (conn, cursor, statement, ...)
    event.listen(engine, "before_cursor_execute", listener)
    try:
        stale = [work_journal.is_stale(role) for role in roles]
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    assert stale == [True] * 4
    assert statements == []


# --- Quick-log suggestions ------------------------------------------------------------------


@pytest.fixture
def pills(db_session):
    """OpenRouter mock for the suggestions: replies with ``state["reply"]`` (JSON-encoded unless
    it is a string); ``state["status"]`` != 200 fails the call. ``state["calls"]`` has the prompts."""
    state = {"reply": {"suggestions": ["Reviewed pull requests", "Continued the retry queue"]}, "status": 200, "calls": []}

    def handle(request: httpx.Request) -> httpx.Response:
        state["calls"].append(json.loads(request.content)["messages"][-1]["content"])
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": {"message": "boom"}})
        reply = state["reply"]
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(
            200, json={"id": "c", "model": "m", "choices": [{"message": {"role": "assistant", "content": content}}]}
        )

    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    state["service"] = OpenRouterService(db_session, settings, transport=httpx.MockTransport(handle))
    return state


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ('```json\n{"suggestions": ["Reviewed PRs.", "reviewed prs", "  Fixed   CI  "]}\n```', ["Reviewed PRs", "Fixed CI"]),
        ('{"suggestions": "Reviewed PRs"}', []),
        ("Reviewed PRs", []),
        ('["Reviewed PRs"]', []),
        ('{"suggestions": [1, "", "x' + "y" * 80 + '"]}', ["x" + "y" * (work_journal.MAX_SUGGESTION_CHARS - 1)]),
        (
            json.dumps({"suggestions": [f"Task {i}" for i in range(10)]}),
            [f"Task {i}" for i in range(work_journal.MAX_SUGGESTIONS)],
        ),
    ],
)
def test_parse_suggestions_reply(reply, expected):
    assert work_journal.parse_suggestions_reply(reply) == expected


def test_suggestions_are_drafted_from_the_latest_notes_once(db_session, pills):
    role = _role(db_session)
    assert not work_journal.suggestions_stale(role)  # no notes, nothing to draft
    for day in range(1, 21):
        _note(db_session, role, date(2026, 11, day), f"Note {day}")
    assert work_journal.suggestions_stale(role)

    assert work_journal.refresh_suggestions(db_session, role, pills["service"]) == []
    assert role.journal_suggestions == ["Reviewed pull requests", "Continued the retry queue"]
    assert not work_journal.suggestions_stale(role)
    prompt = pills["calls"][0]
    assert "- 2026-11-20: Note 20" in prompt and "- 2026-11-06: Note 6" in prompt
    assert "2026-11-05" not in prompt  # only the latest SUGGESTION_SOURCE_NOTES

    assert work_journal.refresh_suggestions(db_session, role, pills["service"]) == []
    assert len(pills["calls"]) == 1  # not stale: no call

    _note(db_session, role, date(2026, 11, 25), "Note 25")
    assert work_journal.suggestions_stale(role)


def test_a_malformed_reply_is_not_retried_until_the_notes_change(db_session, pills):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    pills["reply"] = "Sure! Here are some ideas"
    assert work_journal.refresh_suggestions(db_session, role, pills["service"]) == []
    assert role.journal_suggestions is None and not work_journal.suggestions_stale(role)


def test_a_failing_model_keeps_the_previous_suggestions(db_session, pills):
    role = _role(db_session)
    _note(db_session, role, date(2026, 11, 2), "Python work.")
    work_journal.refresh_suggestions(db_session, role, pills["service"])
    previous = role.journal_suggestions

    _note(db_session, role, date(2026, 11, 3), "More Python work.")
    pills["status"] = 500
    warnings = work_journal.refresh_suggestions(db_session, role, pills["service"])
    assert len(warnings) == 1 and "suggestions could not be drafted" in warnings[0]
    assert role.journal_suggestions == previous and work_journal.suggestions_stale(role)


def test_deleting_every_note_clears_the_suggestions(db_session, pills):
    role = _role(db_session)
    note = _note(db_session, role, date(2026, 11, 2), "Python work.")
    work_journal.refresh_suggestions(db_session, role, pills["service"])
    db_session.delete(note)
    db_session.commit()
    db_session.refresh(role)

    assert work_journal.suggestions_stale(role)
    assert work_journal.refresh_suggestions(db_session, role, pills["service"]) == []
    assert (role.journal_suggestions, role.journal_suggestions_hash) == (None, None)
    assert len(pills["calls"]) == 1


def test_recent_days(db_session):
    today = date(2026, 12, 5)
    role, other = _role(db_session), _role(db_session, employer="Other")
    for day in (date(2026, 11, 28), date(2026, 11, 29), date(2026, 12, 3), date(2026, 12, 5), date(2026, 12, 5)):
        _note(db_session, role, day, "Work.")
    assert work_journal.recent_days(db_session, [role.id, other.id], today) == {
        role.id: [date(2026, 11, 29), date(2026, 12, 3), date(2026, 12, 5)]
    }
    assert work_journal.recent_days(db_session, [], today) == {}
