"""``app.tasks.interview_prep``: the prep sheet of a planned interview round, queued once by
itself for the next round (or on request) when its type is set, and made by the worker."""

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
    return prepare(db_session, llm["service"], job.args[1])


@pytest.mark.parametrize(
    ("title", "family"),
    [
        ("HR screening", "hr"),
        ("Culture match", "hr"),
        ("Technical", "technical"),
        ("Live coding", "technical"),
        ("System design", "technical"),
        ("Home assignment", "technical"),
        ("Case study", "technical"),
        ("Practical trial", "technical"),
        ("People skills", "hr"),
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


def test_the_sheet_of_a_held_round_is_made_again(with_key, db_session, fake_queue, llm):
    app_id, round_id, url = _made(with_key, db_session, fake_queue, llm)
    with_key.put(f"{url}/questions", json={"question": ASK[0], "wording": ""})
    with_key.patch(f"{BASE}/{app_id}/events/{round_id}", json={"planned": False})
    with_key.post(f"{BASE}/{app_id}/events", json={"status": "OFFER"})
    assert with_key.post(url).status_code == 202
    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert (sheet["status"], sheet["questions"]) == ("done", {})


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
    assert "### Watch out for" not in text  # the second call named nothing, which fails no sheet
    assert len(llm["prompts"]) == 2 and "- **Kubernetes:**" in llm["prompts"][1]  # it reads the finished sheet
    # A likely answer with no note to cite asks for the candidate's own example.
    assert f"Describe it briefly. {YOUR_EXAMPLE}" in text
    assert "1. How is on-call shared?" in text and "3. Who reviews design changes?" in text


def test_regenerating_keeps_the_sheet_until_the_new_one_is_made(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    url = f"{BASE}/{app_id}/events/{round_id}"
    llm["reply"] = _reply(note_id)
    with_key.post(f"{url}/prep-sheet")
    _run(db_session, llm, fake_queue)
    text = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]["text"]

    sheet = _round(with_key.post(f"{url}/prep-sheet").json(), round_id)["prep_sheet"]
    assert (sheet["status"], sheet["text"]) == ("queued", text)
    # A failure keeps it too.
    llm["status"] = 500
    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert sheet["status"] == "failed" and sheet["error"] and sheet["text"] == text


def test_the_sheet_cannot_be_edited(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    url = f"{BASE}/{app_id}/events/{round_id}"
    llm["reply"] = _reply(note_id)
    with_key.post(f"{url}/prep-sheet")
    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.patch(url, json={"prep_sheet_text": "My own prep"}).json(), round_id)["prep_sheet"]
    assert sheet["text"].startswith("### They'll probe") and sheet["edited"] is False


def _made(client, db_session, fake_queue, llm) -> tuple[int, int, str]:
    app_id, round_id, note_id = _setup(client, db_session)
    llm["reply"] = _reply(note_id)
    url = f"{BASE}/{app_id}/events/{round_id}/prep-sheet"
    client.post(url)
    _run(db_session, llm, fake_queue)
    return app_id, round_id, url


def test_the_users_own_answers(with_key, db_session, fake_queue, llm):
    app_id, round_id, url = _made(with_key, db_session, fake_queue, llm)

    def answer(question, text):
        return with_key.put(f"{url}/answers", json={"question": question, "answer": text})

    body = answer("Why Python?", " It fit.\nWe knew it. ").json()
    sheet = _round(body, round_id)["prep_sheet"]
    assert sheet["answers"] == {"Why Python?": "It fit.\nWe knew it."}
    assert "I chose it for the team." in sheet["text"]  # the original stays, to go back to
    assert answer("Not in the sheet?", "x").status_code == 409
    assert _round(answer("Why Python?", " \n").json(), round_id)["prep_sheet"]["answers"] == {}

    other = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id + 1)["id"]
    no_sheet = f"{BASE}/{app_id}/events/{other}/prep-sheet"
    assert with_key.put(f"{no_sheet}/answers", json={"question": "Why?", "answer": "x"}).status_code == 409
    assert with_key.put(f"{no_sheet}/questions/a", json={"section": "likely", "question": "Q"}).status_code == 409


def test_the_users_own_questions(with_key, db_session, fake_queue, llm):
    _, round_id, url = _made(with_key, db_session, fake_queue, llm)

    def put(key, **question):
        r = with_key.put(f"{url}/questions/{key}", json={"section": "likely", **question})
        return _round(r.json(), round_id)["prep_sheet"]["own_questions"]

    put("a", question="Why us?")
    own = put("b", question="Notice period?", section="probes")
    assert [(q["id"], q["section"], q["answer"]) for q in own] == [("a", "likely", ""), ("b", "probes", "")]
    own = put("a", question="Why this team?", answer="The people.")
    assert [(q["id"], q["question"], q["answer"]) for q in own] == [
        ("a", "Why this team?", "The people."),
        ("b", "Notice period?", ""),
    ]
    assert [q["id"] for q in put("a", question=" ")] == ["b"]
    assert put("c", question="How do you decide?", section="ask")[-1]["section"] == "ask"


def test_the_sheets_questions_are_reworded_and_removed(with_key, db_session, fake_queue, llm):
    _, round_id, url = _made(with_key, db_session, fake_queue, llm)

    def put(question, wording):
        return with_key.put(f"{url}/questions", json={"question": question, "wording": wording})

    assert put("Why Python?", " Why not Go? ").status_code == 200
    sheet = _round(put(ASK[0], " ").json(), round_id)["prep_sheet"]
    assert sheet["questions"] == {"Why Python?": "Why not Go?", ASK[0]: ""}
    assert "Why Python?" in sheet["text"] and ASK[0] in sheet["text"]
    # The answer is still stored by the sheet's own wording.
    body = with_key.put(f"{url}/answers", json={"question": "Why Python?", "answer": "Mine"}).json()
    sheet = _round(body, round_id)["prep_sheet"]
    assert (sheet["answers"], sheet["questions"]["Why Python?"]) == ({"Why Python?": "Mine"}, "Why not Go?")
    assert put("Not in the sheet?", "x").status_code == 409


def test_a_new_sheet_drops_every_edit(with_key, db_session, fake_queue, llm):
    app_id, round_id, url = _made(with_key, db_session, fake_queue, llm)
    with_key.put(f"{url}/answers", json={"question": "Why Python?", "answer": "Mine"})
    with_key.put(f"{url}/questions", json={"question": ASK[0], "wording": ""})
    with_key.put(f"{url}/questions/a", json={"section": "likely", "question": "Why us?"})

    def after_run():
        with_key.post(url)
        _run(db_session, llm, fake_queue)
        sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
        return sheet["status"], sheet["answers"], sheet["questions"], [q["id"] for q in sheet["own_questions"]]

    llm["status"] = 500
    assert after_run() == ("failed", {"Why Python?": "Mine"}, {ASK[0]: ""}, ["a"])
    llm["status"] = 200
    assert after_run() == ("done", {}, {}, [])


def test_the_sheet_is_read_only_while_a_new_one_is_made(with_key, db_session, fake_queue, llm):
    _, round_id, url = _made(with_key, db_session, fake_queue, llm)

    def edits() -> set[int]:
        own = {"section": "likely", "question": "Why us?"}
        return {
            with_key.put(f"{url}/answers", json={"question": "Why Python?", "answer": "Mine"}).status_code,
            with_key.put(f"{url}/questions", json={"question": ASK[0], "wording": "x"}).status_code,
            with_key.put(f"{url}/questions/a", json=own).status_code,
        }

    assert _round(with_key.post(url).json(), round_id)["prep_sheet"]["replacing"] is True
    assert edits() == {409}
    _run(db_session, llm, fake_queue)
    assert edits() == {200}
    # Adding what to watch out for keeps the edits.
    sheet = _round(with_key.post(f"{url}?if_missing=true").json(), round_id)["prep_sheet"]
    assert (sheet["status"], sheet["replacing"]) == ("queued", False)
    assert edits() == {200}
    event = _run(db_session, llm, fake_queue)
    assert event.prep_sheet["answers"] == {"Why Python?": "Mine"}


def test_the_sheet_says_what_changed_since_it_was_made(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    url = f"{BASE}/{app_id}/events/{round_id}"
    llm["reply"] = _reply(note_id)

    def make():
        with_key.post(f"{url}/prep-sheet")
        _run(db_session, llm, fake_queue)
        db_session.expire_all()

    def changed() -> list[str]:
        one = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]["changed"]
        [listed] = with_key.get(BASE).json()["items"]
        assert _round(listed, round_id)["prep_sheet"]["changed"] == one
        return one

    make()
    assert changed() == []
    # The round's own details are not what the questions are about; its type is.
    with_key.patch(url, json={"note": "x", "occurred_at": "2030-01-02T10:00:00Z", "duration_minutes": 45})
    assert changed() == []
    with_key.patch(url, json={"title": "Final"})
    assert changed() == ["round"]
    make()

    application = db_session.get(Application, app_id)
    application.generated_cv.summary = "Backend developer who led a payments team."
    application.job_parse_result.description = "Now with Kafka"
    db_session.query(WorkHistoryEntry).one().context = "Ran the payments team."
    db_session.get(WorkJournalEntry, note_id).body = "Fixed the March outage in an hour"
    db_session.commit()
    assert changed() == ["cv", "posting", "history", "journal"]
    make()
    assert changed() == []

    # While the CV is being made again there is nothing to offer yet.
    application = db_session.get(Application, app_id)
    application.generated_cv.status = GeneratedCV.STATUS_RUNNING
    db_session.commit()
    assert "cv" not in changed()

    # A held round is not prepared for again.
    with_key.patch(f"{BASE}/{app_id}/events/{round_id}", json={"title": "Technical"})
    assert changed() == ["round"]
    with_key.patch(url, json={"planned": False})
    assert changed() == []


def test_a_sheet_made_before_changes_were_recorded_can_be_made_again(with_key, db_session):
    app_id, round_id, _ = _setup(with_key, db_session)
    db_session.get(ApplicationEvent, round_id).prep_sheet = {
        "status": "done",
        "round_type": "Technical",
        "text": "### Likely questions",
    }
    db_session.commit()
    url = f"{BASE}/{app_id}"
    assert _round(with_key.get(url).json(), round_id)["prep_sheet"]["changed"] == ["unknown"]
    with_key.post(f"{url}/events", json={"status": "REJECTED"})
    assert _round(with_key.get(url).json(), round_id)["prep_sheet"]["changed"] == []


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
    assert prepare(db_session, llm["service"], "an-older-job") is None
    assert llm["prompts"] == []  # nor paid for
    db_session.expire_all()
    assert db_session.get(ApplicationEvent, round_id).prep_sheet["status"] == "queued"


def test_parse_reply_keeps_only_three_questions_and_the_first_probe_per_line():
    reply = _reply(1, ask_them=[*ASK, "A fourth?"])
    reply["probes"].append({"point": 1, "question": "Again?", "answer": "Twice.", "journal": []})
    sheet = parse_reply(json.dumps(reply), point_count=2, note_ids={1})
    assert [q["question"] for q in sheet["ask_them"]] == ASK
    assert [p["question"] for p in sheet["probes"]] == ["Why Python?", "How big was the migration?"]
    assert sheet["likely"][0]["journal"] == [1]


POSTING = "You will run our Kubernetes clusters.\n\n- On-call, shared by the team: 1 week in 6."


def test_only_passages_of_the_posting_are_quoted():
    reply = _reply(
        1,
        gaps=[
            {"requirement": "Kubernetes", "answer": "a", "posting": "“run our  kubernetes clusters”"},
            {"requirement": "Terraform", "answer": "a", "posting": "five years of Terraform"},
            {"requirement": "Partial word", "answer": "a", "posting": "our Kube"},
            {"requirement": "Nothing", "answer": "a", "posting": "-"},
        ],
        likely=[
            {"question": "q", "answer": "a", "key": "Lead with it", "posting": "On-call shared by the team", "point": 2},
            {"question": "q", "answer": "a", "posting": None, "point": 3},
        ],
        ask_them=[{"question": ASK[0], "posting": "1 week in 6"}, {"question": ASK[1], "posting": "made up"}, ASK[2]],
    )
    sheet = parse_reply(json.dumps(reply), point_count=2, note_ids=set(), posting=POSTING)
    assert [g["posting"] for g in sheet["gaps"]] == ["run our kubernetes clusters", "", "", ""]
    assert [(q["key"], q["posting"], q["point"]) for q in sheet["likely"]] == [
        ("Lead with it", "On-call shared by the team", 2),
        ("", "", None),  # there is no line 3
    ]
    assert [q["posting"] for q in sheet["ask_them"]] == ["1 week in 6", "", ""]


def test_the_sheet_says_what_it_is_based_on(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    db_session.get(Application, app_id).job_parse_result.description = POSTING
    db_session.commit()
    reply = _reply(
        note_id,
        brief="Expect depth on the migration; Kubernetes is the gap.",
        watch_out="They run Kubernetes on-call.\nSay how your Docker work at Acme carries over.",
    )
    reply["probes"][0]["key"] = "Lead with the team"
    reply["gaps"][0]["posting"] = "run our Kubernetes clusters"
    reply["likely"][0] |= {"key": "Own the outage", "posting": "On-call, shared by the team", "point": 2}
    reply["ask_them"] = [{"question": q, "posting": "1 week in 6"} for q in ASK]
    llm["reply"] = reply
    with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet")
    _run(db_session, llm, fake_queue)

    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert sheet["sources"] == {"cv_lines": 3, "posting": True, "journal_notes": 1}
    text = sheet["text"]
    assert text.startswith("### The round in short\n\nExpect depth on the migration; Kubernetes is the gap.\n")
    assert "\n### Watch out for\n\nThey run Kubernetes on-call. Say how your Docker work at Acme carries over.\n" in text
    assert "- **Q:** Why Python?\n- **In short:** Lead with the team\n- **A:** I chose it" in text
    assert "not Kubernetes. _Posting:_ “run our Kubernetes clusters”\n" in text
    assert "**Q: Tell me about an incident.**\n_In short:_ Own the outage\nThe outage in March. _Your notes:_" in text
    assert (
        "\n_Posting:_ “On-call, shared by the team”\n_Your CV:_ “Migrated twelve services to Python 3.” _(Dev at Acme)_"
        in text
    )
    assert "1. How is on-call shared? _Posting:_ “1 week in 6”" in text


# --------------------------------------------------------------------------- made by itself


def test_typing_the_next_round_queues_its_sheet_once(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session, title="")
    url = f"{BASE}/{app_id}/events/{round_id}"
    with_key.patch(url, json={"note": "Ask about the team"})
    assert _jobs(fake_queue) == []  # no type yet

    body = with_key.patch(url, json={"title": "Technical"}).json()
    assert _round(body, round_id)["prep_sheet"]["status"] == "queued"
    llm["reply"] = _reply(note_id)
    _run(db_session, llm, fake_queue)
    text = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]["text"]

    # Whatever changes about the round, its sheet stays.
    for change in ({"title": "HR screening"}, {"occurred_at": "2030-01-02T10:00:00Z"}, {"note": "x"}):
        sheet = _round(with_key.patch(url, json=change).json(), round_id)["prep_sheet"]
        assert (sheet["status"], sheet["text"], sheet["round_type"]) == ("done", text, "Technical")
    assert len(_jobs(fake_queue)) == 1


def test_a_failed_sheet_is_not_tried_again_by_itself(with_key, db_session, fake_queue, llm):
    app_id, round_id, _ = _setup(with_key, db_session, title="")
    url = f"{BASE}/{app_id}/events/{round_id}"
    with_key.patch(url, json={"title": "Technical"})
    llm["status"] = 500
    _run(db_session, llm, fake_queue)
    with_key.patch(url, json={"title": "Final"})
    with_key.post(f"{url}/prep-sheet?if_missing=true")
    assert len(_jobs(fake_queue)) == 1


def test_only_the_next_round_of_the_interview_stage_is_prepared(with_key, db_session, fake_queue):
    app_id, first, _ = _setup(with_key, db_session, title="")
    url = f"{BASE}/{app_id}"
    second = with_key.get(url).json()["planned_events"][1]["id"]
    with_key.patch(f"{url}/events/{second}", json={"title": "Final"})
    assert _jobs(fake_queue) == []  # the first round comes before it

    # Back to Applied: typing the round prepares nothing until the interview stage is entered.
    with_key.post(f"{url}/events", json={"status": "APPLIED"})
    with_key.patch(f"{url}/events/{first}", json={"title": "Technical"})
    assert _jobs(fake_queue) == []
    with_key.post(f"{url}/events", json={"status": "INTERVIEW"})
    assert [j.args[0] for j in _jobs(fake_queue)] == [first]

    # Holding the first makes the second the next one.
    with_key.patch(f"{url}/events/{first}", json={"planned": False})
    assert [j.args[0] for j in _jobs(fake_queue)] == [first, second]


def test_nothing_is_queued_without_a_key(client, db_session, fake_queue):
    app_id, round_id, _ = _setup(client, db_session, title="")
    res = client.patch(f"{BASE}/{app_id}/events/{round_id}", json={"title": "Technical"})
    assert res.status_code == 200 and _round(res.json(), round_id)["prep_sheet"] is None
    assert _jobs(fake_queue) == []


def test_nothing_is_queued_while_the_cv_is_being_made(with_key, db_session, fake_queue):
    app_id, round_id, _ = _setup(with_key, db_session, title="")
    application = db_session.get(Application, app_id)
    application.generated_cv.status = GeneratedCV.STATUS_QUEUED
    db_session.commit()
    with_key.patch(f"{BASE}/{app_id}/events/{round_id}", json={"title": "Technical"})
    assert _jobs(fake_queue) == []


def test_if_missing_never_replaces_a_sheet(with_key, db_session, fake_queue, llm):
    app_id, _, note_id = _setup(with_key, db_session)
    later = with_key.get(f"{BASE}/{app_id}").json()["planned_events"][1]["id"]
    url = f"{BASE}/{app_id}/events/{later}"
    with_key.patch(url, json={"title": "Final"})
    before = len(_jobs(fake_queue))
    # Any planned round can be asked for this way, as the Prepare view does when opened.
    assert with_key.post(f"{url}/prep-sheet?if_missing=true").status_code == 202
    assert len(_jobs(fake_queue)) == before + 1
    llm["reply"] = _reply(note_id, watch_out="They doubt your scale.")
    _run(db_session, llm, fake_queue)
    with_key.patch(url, json={"title": "Technical"})  # out of date, but there

    res = with_key.post(f"{url}/prep-sheet?if_missing=true")
    sheet = _round(res.json(), later)["prep_sheet"]
    assert res.status_code == 202 and (sheet["status"], sheet["round_type"]) == ("done", "Final")
    assert len(_jobs(fake_queue)) == before + 1


def test_a_sheet_without_a_watch_out_gets_only_that_once(with_key, db_session, fake_queue, llm):
    app_id, round_id, note_id = _setup(with_key, db_session)
    url = f"{BASE}/{app_id}/events/{round_id}/prep-sheet"
    with_key.post(url)
    llm["reply"] = _reply(note_id, brief="The migration.")
    _run(db_session, llm, fake_queue)
    before = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]

    # Opening the round asks for the part; the model is down, so the sheet stays as good as it was.
    queued = _round(with_key.post(f"{url}?if_missing=true").json(), round_id)["prep_sheet"]
    assert (queued["status"], queued["text"]) == ("queued", before["text"])
    llm["status"] = 500
    _run(db_session, llm, fake_queue)
    after = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert after == before
    # Not tried again by itself.
    jobs = len(_jobs(fake_queue))
    assert _round(with_key.post(f"{url}?if_missing=true").json(), round_id)["prep_sheet"]["status"] == "done"
    assert len(_jobs(fake_queue)) == jobs


def test_the_watch_out_is_added_to_an_existing_sheet(with_key, db_session, fake_queue, llm):
    app_id, round_id, _ = _setup(with_key, db_session)
    old = "### The round in short\n\nThe migration.\n\n### Likely questions\n\n**Q: Why?**\nBecause.\n"
    db_session.get(ApplicationEvent, round_id).prep_sheet = {"status": "done", "round_type": "Technical", "text": old}
    db_session.commit()
    with_key.post(f"{BASE}/{app_id}/events/{round_id}/prep-sheet?if_missing=true")
    llm["reply"] = {"theirs": "a", "yours": "b", "watch_out": "They run 300 services, you ran two servers."}
    _run(db_session, llm, fake_queue)
    sheet = _round(with_key.get(f"{BASE}/{app_id}").json(), round_id)["prep_sheet"]
    assert sheet["status"] == "done" and len(llm["prompts"]) == 1
    remark = "### Watch out for\n\nThey run 300 services, you ran two servers.\n\n"
    assert sheet["text"] == old.replace("### Likely", f"{remark}### Likely")


def test_reordering_moves_the_sheet_with_its_round(with_key, db_session, fake_queue, llm):
    app_id, first, note_id = _setup(with_key, db_session)
    url = f"{BASE}/{app_id}"
    second = with_key.get(url).json()["planned_events"][1]["id"]
    with_key.patch(f"{url}/events/{second}", json={"title": "Final"})
    with_key.post(f"{url}/events/{first}/prep-sheet")
    technical = _jobs(fake_queue)[-1]

    # Reordered while the sheet is being made: it still lands on the technical round, and the
    # round that is next now gets its own.
    body = with_key.put(f"{url}/planned-order", json={"event_ids": [second, first]}).json()
    assert [(e["title"], e["prep_sheet"]["status"]) for e in body["planned_events"]] == [
        ("Final", "queued"),
        ("Technical", "queued"),
    ]
    assert len(_jobs(fake_queue)) == 2
    llm["reply"] = _reply(note_id)
    db_session.expire_all()
    assert prepare(db_session, llm["service"], technical.args[1]).title == "Technical"
    assert "Round type: Technical" in llm["prompts"][0]

    body = with_key.put(f"{url}/planned-order", json={"event_ids": [second, first]}).json()
    assert [(e["title"], e["prep_sheet"]["status"]) for e in body["planned_events"]] == [
        ("Technical", "done"),
        ("Final", "queued"),
    ]
    assert len(_jobs(fake_queue)) == 2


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
    url = f"{BASE}/{app_id}/events/{round_id}/prep-sheet"
    with_key.put(f"{url}/answers", json={"question": "Why Python?", "answer": "Mine"})
    with_key.put(f"{url}/questions/a", json={"section": "likely", "question": "Why us?"})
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
        assert first.prep_sheet["answers"] == {"Why Python?": "Mine"}
        assert [q["question"] for q in first.prep_sheet["own_questions"]] == ["Why us?"]
        assert second.prep_sheet["status"] == "failed" and second.prep_sheet["text"] == "Earlier sheet"
