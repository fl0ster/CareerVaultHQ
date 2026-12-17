"""``app.tasks.interview_prep``: the prep sheet of a planned interview round, queued from the
interview card once the round's type is set and made by the worker."""

# ruff: noqa: F811  (the ``llm`` and ``with_key`` fixtures are imported from test_career_growth)

import io
import json
from datetime import date

import pytest

from app.db import session_factory
from app.models import Application, ApplicationEvent, GeneratedCV, WorkHistoryEntry, WorkJournalEntry
from app.services import account_export
from app.tasks.interview_prep import (
    YOUR_EXAMPLE,
    cv_points,
    parse_reply,
    prepare,
    remap_note_links,
    round_family,
)
from app.tenancy import tenant_context
from tests.test_account_export_api import _export, _settings
from tests.test_applications_api import BASE, seed_cv_inputs, seed_evaluation
from tests.test_career_growth import llm, with_key  # noqa: F401  (fixtures)

ASK = ["How is on-call shared?", "What would success look like after 6 months?", "Who reviews design changes?"]


def _reply(note_id: int, **overrides) -> dict:
    return {
        "probes": [
            {"point": 1, "question": "Why Python?", "answer": "I chose it for the team.", "journal": [note_id]},
            {"point": 2, "question": "How big was the migration?", "answer": "Twelve services.", "journal": []},
            {"point": 99, "question": "Not a line", "answer": "x", "journal": []},
        ],
        "gaps": [{"requirement": "Kubernetes", "answer": "I have run Docker in production, not Kubernetes."}],
        "likely": [
            {"question": "Tell me about an incident.", "answer": "The outage in March.", "journal": [note_id, 424242]},
            {"question": "A conflict with a colleague?", "answer": "Describe it briefly.", "journal": []},
        ],
        "ask_them": ASK,
        **overrides,
    }


def _jobs(fake_queue):
    return [j for j in fake_queue.jobs if j.func_name.endswith("prepare_interview")]


def _setup(client, db_session, *, title="Technical") -> tuple[int, int, int]:
    """An application with two planned rounds (the first of type ``title``), a finished CV and
    one journal note; returns (application id, first round id, note id)."""
    seed_cv_inputs(client, db_session)
    app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session).id}).json()["id"]
    for key in ("APPLIED", "INTERVIEW"):
        assert client.post(f"{BASE}/{app_id}/events", json={"status": key}).status_code == 201
    body = client.patch(f"{BASE}/{app_id}", json={"interview_rounds": 2}).json()
    round_id = body["planned_events"][0]["id"]
    if title:
        client.patch(f"{BASE}/{app_id}/events/{round_id}", json={"title": title})

    position = db_session.query(WorkHistoryEntry).one()
    note = WorkJournalEntry(work_history_id=position.id, logged_on=date(2024, 3, 12), body="Fixed the March outage")
    db_session.add(note)
    application = db_session.get(Application, app_id)
    cv = application.generated_cv
    cv.status = GeneratedCV.STATUS_FINISHED
    cv.summary = "Backend developer with six years of Python."
    cv.pipeline = {
        "main": [
            {
                "id": position.id,
                "role": "Dev",
                "employer": "Acme",
                "context": "Migrated twelve services to Python 3. Cut the build time in half. Ok.",
            }
        ],
        "early": [],
    }
    db_session.commit()
    return app_id, round_id, note.id


def _round(body: dict, round_id: int) -> dict:
    return next(e for e in body["planned_events"] + body["events"] if e["id"] == round_id)


def _run(db_session, llm, fake_queue):
    job = _jobs(fake_queue)[-1]
    db_session.expire_all()
    return prepare(db_session, db_session.get(ApplicationEvent, job.args[0]), llm["service"], job.args[1])


@pytest.mark.parametrize(
    ("title", "family"),
    [
        ("HR screening", "hr"),
        ("Culture match", "hr"),
        ("Technical", "technical"),
        ("Live coding", "technical"),
        ("System design", "technical"),
        ("Home assignment", "technical"),
        ("Hiring manager", "manager"),
        ("Final", "manager"),
        ("Team meeting", "manager"),
        ("Coffee chat", None),
    ],
)
def test_round_types_map_to_families(title, family):
    assert round_family(title) == family


def test_a_round_without_a_type_is_not_prepared(with_key, db_session, fake_queue):
    app_id, round_id, _ = _setup(with_key, db_session, title="")
    res = with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    assert res.status_code == 409 and "round type" in res.json()["detail"]
    assert _jobs(fake_queue) == []


def test_a_held_round_is_not_prepared(with_key, db_session, fake_queue):
    app_id, round_id, _ = _setup(with_key, db_session)
    with_key.patch(f"{BASE}/{app_id}/events/{round_id}", json={"planned": False})
    assert with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet").status_code == 409


def test_no_key_means_no_sheet(client, db_session, fake_queue):
    app_id, round_id, _ = _setup(client, db_session)
    assert client.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet").status_code == 503
    assert _jobs(fake_queue) == []


def test_unknown_round_is_404(with_key, db_session):
    app_id, _, _ = _setup(with_key, db_session)
    assert with_key.post(f"{BASE}/{app_id}/events/987654/prep-sheet").status_code == 404


def test_the_worker_makes_the_sheet(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    llm["reply"] = _reply(note_id)

    res = with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    assert res.status_code == 202
    assert _round(res.json(), round_id)["prep_sheet"]["status"] == "queued"
    # Asking again while it is queued queues nothing more.
    with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    [job] = _jobs(fake_queue)
    assert job.args[0] == round_id and job.meta["title"] == "Title 0"

    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert sheet["status"] == "done" and sheet["round_type"] == "Technical" and sheet["edited"] is False
    text = sheet["text"]

    # The prompt: the round type's focus, the numbered CV lines, the note with its id, the job.
    prompt = llm["prompts"][0]
    assert "Round type: Technical" in prompt and "This is a technical round" in prompt
    assert "1. (Summary) Backend developer with six years of Python." in prompt
    assert "2. (Dev at Acme) Migrated twelve services to Python 3." in prompt
    assert "3. (Dev at Acme) Cut the build time in half." in prompt
    assert "Ok." not in prompt.split("Candidate's work history")[0]  # fragments are no CV points
    assert f"[{note_id}] 2024-03-12, Dev at Acme: Fixed the March outage" in prompt
    assert "Job: Title 0" in prompt and "Desc" in prompt

    # One probe per known CV line, the line quoted; the note linked; the unknown id dropped.
    assert "### They'll probe these lines" in text
    assert "**“Backend developer with six years of Python.”** _(Summary)_" in text
    assert "Not a line" not in text
    position = db_session.query(WorkHistoryEntry).one()
    link = f"[12 Mar 2024 · Acme](#/employment/{position.id}/{note_id})"
    assert text.count(link) == 2 and "424242" not in text
    assert "- **Kubernetes:** I have run Docker in production, not Kubernetes." in text
    # A likely answer with no note to cite asks for the candidate's own example.
    assert f"Describe it briefly. {YOUR_EXAMPLE}" in text
    assert "1. How is on-call shared?" in text and "3. Who reviews design changes?" in text


def test_the_sheet_can_be_edited_and_regenerating_keeps_it_meanwhile(
    with_key,
    db_session,
    fake_queue,
    llm,
):
    app_id, round_id, note_id = _setup(with_key, db_session)
    url = f"{BASE}/{app_id}/events/{round_id}"
    # Nothing to edit yet.
    assert with_key.patch(url, json={"prep_sheet_text": "x"}).status_code == 409

    llm["reply"] = _reply(note_id)
    with_key.post(f"{url}/prep-sheet")
    assert with_key.patch(url, json={"prep_sheet_text": "x"}).status_code == 409  # still being made
    _run(db_session, llm, fake_queue)

    body = with_key.patch(url, json={"prep_sheet_text": "My own prep"}).json()
    sheet = _round(body, round_id)["prep_sheet"]
    assert (sheet["text"], sheet["edited"]) == ("My own prep", True)

    # Regenerating shows the edited sheet until the new one is made; a failure keeps it.
    sheet = _round(with_key.post(f"{url}/prep-sheet").json(), round_id)["prep_sheet"]
    assert (sheet["status"], sheet["text"]) == ("queued", "My own prep")
    llm["status"] = 500
    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert sheet["status"] == "failed" and sheet["error"] and sheet["text"] == "My own prep"


@pytest.mark.parametrize(
    "reply",
    [
        "not json",
        {"likely": [], "ask_them": ASK},
        {"likely": [{"question": "q", "answer": "a"}], "ask_them": ASK[:2]},
    ],
)
def test_an_invalid_reply_fails(with_key, db_session, fake_queue, llm, reply):
    app_id, round_id, _ = _setup(with_key, db_session)
    llm["reply"] = reply
    with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert sheet["status"] == "failed" and sheet["text"] is None


def test_a_superseded_run_is_dropped(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    event = db_session.get(ApplicationEvent, round_id)
    assert prepare(db_session, event, llm["service"], "an-older-job") is None
    db_session.expire_all()
    assert db_session.get(ApplicationEvent, round_id).prep_sheet["status"] == "queued"


def test_parse_reply_keeps_only_three_questions_and_the_first_probe_per_line():
    reply = _reply(1, ask_them=[*ASK, "A fourth?"])
    reply["probes"].append({"point": 1, "question": "Again?", "answer": "Twice.", "journal": []})
    sheet = parse_reply(json.dumps(reply), point_count=2, note_ids={1})
    assert sheet["ask_them"] == ASK
    assert [p["question"] for p in sheet["probes"]] == ["Why Python?", "How big was the migration?"]
    assert sheet["likely"][0]["journal"] == [1]


def test_cv_points_follow_the_users_edits(with_key, db_session):
    app_id, _, _ = _setup(with_key, db_session)
    application = db_session.get(Application, app_id)
    base = application.generated_cv
    position = db_session.query(WorkHistoryEntry).one()
    edited = GeneratedCV(
        job_parse_result_id=base.job_parse_result_id,
        status=GeneratedCV.STATUS_FINISHED,
        base_cv_id=base.id,
        summary="Edited summary of the candidate.",
        overrides={"contexts": {str(position.id): "Led the payments team through a rewrite."}},
    )
    db_session.add(edited)
    db_session.flush()
    application.generated_cv_id = edited.id
    db_session.commit()
    db_session.refresh(application)
    assert [(p.where, p.text) for p in cv_points(db_session, application)] == [
        ("Summary", "Edited summary of the candidate."),
        ("Dev at Acme", "Led the payments team through a rewrite."),
    ]
    # No finished CV: nothing to probe.
    edited.status = GeneratedCV.STATUS_FAILED
    db_session.commit()
    assert cv_points(db_session, application) == []


def test_remap_note_links():
    text = "A [12 Mar 2024 · Acme](#/employment/3/7) and [gone](#/employment/3/8)."
    assert remap_note_links(text, {3: 30}, {7: 70}) == "A [12 Mar 2024 · Acme](#/employment/30/70) and gone."


def test_restore_remaps_the_sheets_links(with_key, db_session, engine, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    llm["reply"] = _reply(note_id)
    with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    _run(db_session, llm, fake_queue)
    # The second round's sheet was still queued when exported.
    other = db_session.get(Application, app_id).plan[1]
    other.title = "HR screening"
    other.prep_sheet = {"status": "queued", "rq_job_id": "x", "text": "Earlier sheet"}
    db_session.commit()
    blob = _export(with_key)

    with tenant_context("fresh"), session_factory(engine)() as session:
        account_export.restore(session, _settings(), account_export.read_archive(io.BytesIO(blob)))
        position = session.query(WorkHistoryEntry).one()
        note = session.query(WorkJournalEntry).one()
        first, second = session.query(Application).one().plan
        assert (position.id, note.id) != (db_session.query(WorkHistoryEntry).one().id, note_id)
        assert f"(#/employment/{position.id}/{note.id})" in first.prep_sheet["text"]
        assert first.prep_sheet["status"] == "done"
        assert second.prep_sheet["status"] == "failed" and second.prep_sheet["text"] == "Earlier sheet"
