"""``app.tasks.career_growth``: an application's role assessed as a career move, queued when
the application is opened without a current one or reaches ``OFFER`` and run by the worker."""

import json
from datetime import date

import httpx
import pytest

from app.config import Settings, get_settings
from app.main import app as fastapi_app
from app.models import Application, WorkHistoryEntry
from app.services.openrouter import OpenRouterService
from app.tasks.career_growth import assess, parse_reply
from tests.test_applications_api import BASE, seed_cv_inputs, seed_evaluation

REPLY = {
    "score": 8,
    "verdict": "strong step up",
    "recommendation": "Recommended:  it adds team leadership and Kubernetes to your Python backend experience.",
}


@pytest.fixture
def with_key(client):
    """``client`` with an OpenRouter key configured (the assessment is only queued with one)."""
    settings = fastapi_app.dependency_overrides[get_settings]()
    fastapi_app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"openrouter_api_key": "k"})
    return client


@pytest.fixture
def llm(db_session):
    """OpenRouter mock replying with ``state["reply"]`` (a dict is sent as JSON) or failing
    with ``state["status"]``; prompts are kept in ``state["prompts"]``."""
    state = {"reply": REPLY, "status": 200, "prompts": []}

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        state["prompts"].append(body["messages"][-1]["content"])
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": {"message": "boom"}})
        reply = state["reply"]
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(
            200,
            json={"id": "c", "model": "m", "choices": [{"message": {"role": "assistant", "content": content}}]},
        )

    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    state["service"] = OpenRouterService(db_session, settings, transport=httpx.MockTransport(handle))
    return state


def _jobs(fake_queue):
    return [j for j in fake_queue.jobs if j.func_name.endswith("assess_career_growth")]


def _offer(client, db_session, *, states=("APPLIED", "OFFER")) -> int:
    seed_cv_inputs(client, db_session)
    app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session).id}).json()["id"]
    for key in states:
        assert client.post(f"{BASE}/{app_id}/events", json={"status": key}).status_code == 201
    return app_id


def _run(db_session, app_id, llm, fake_queue):
    """Run the queued assessment of ``app_id`` like the worker would."""
    [job] = [j for j in _jobs(fake_queue) if j.args[0] == app_id][-1:]
    db_session.expire_all()
    return assess(db_session, db_session.get(Application, app_id), llm["service"], job.args[1])


def test_reaching_offer_queues_one_assessment(with_key, db_session, fake_queue):
    app_id = _offer(with_key, db_session, states=("APPLIED",))
    assert _jobs(fake_queue) == []  # not an offer yet

    res = with_key.post(f"{BASE}/{app_id}/events", json={"status": "OFFER", "note": "base 20k"})
    growth = res.json()["career_growth"]
    assert growth["status"] == "queued" and growth["score"] is None
    [job] = _jobs(fake_queue)
    assert job.args[0] == app_id and job.id == job.args[1]

    # Other changes while it is queued (or already made) do not queue another one.
    offer = res.json()["events"][-1]
    with_key.patch(f"{BASE}/{app_id}/events/{offer['id']}", json={"note": "base 21k"})
    assert len(_jobs(fake_queue)) == 1


def test_nothing_is_queued_without_work_history(with_key, db_session, fake_queue):
    app_id = _offer(with_key, db_session, states=("APPLIED",))
    for entry in db_session.query(WorkHistoryEntry).all():
        db_session.delete(entry)
    db_session.commit()

    # Nothing to compare the role with.
    res = with_key.post(f"{BASE}/{app_id}/events", json={"status": "OFFER"})
    assert res.json()["career_growth"] is None
    assert _jobs(fake_queue) == []
    assert with_key.post(f"{BASE}/{app_id}/career-growth").status_code == 409


def test_creating_an_application_as_an_offer_queues_it(with_key, db_session, fake_queue):
    seed_cv_inputs(with_key, db_session)
    res = with_key.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session).id, "status": "OFFER"})
    assert res.json()["career_growth"]["status"] == "queued"
    assert len(_jobs(fake_queue)) == 1


def test_no_key_queues_nothing(client, db_session, fake_queue):
    app_id = _offer(client, db_session)
    assert client.get(f"{BASE}/{app_id}").json()["career_growth"] is None
    assert _jobs(fake_queue) == []
    assert client.post(f"{BASE}/{app_id}/career-growth").status_code == 503


def test_the_worker_stores_the_assessment(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session)
    application = _run(db_session, app_id, llm, fake_queue)
    assert application.career_growth["status"] == "done"

    growth = with_key.get(f"{BASE}/{app_id}").json()["career_growth"]
    assert growth["score"] == 8
    assert growth["verdict"] == "Strong step up"
    assert growth["recommendation"].startswith("Recommended: it adds team leadership")
    assert growth["outdated"] is False and growth["generated_at"]

    # The prompt holds the work history and the job.
    prompt = llm["prompts"][0]
    for text in ('"employer": "Acme"', '"role": "Dev"', "\nRole: Title 0", "Company: Acme 0", "Desc"):
        assert text in prompt
    # The list carries it as well.
    [item] = with_key.get(BASE, params={"status": "OFFER"}).json()["items"]
    assert item["career_growth"]["score"] == 8


@pytest.mark.parametrize(
    "reply",
    [
        "not json",
        {"score": 11, "verdict": "Step up", "recommendation": "Recommended: x"},
        {"score": 5, "verdict": "Maybe", "recommendation": "Recommended: x"},
        {"score": 5, "verdict": "Sideways", "recommendation": "  "},
    ],
)
def test_an_invalid_reply_fails_the_assessment(with_key, db_session, fake_queue, llm, reply):
    app_id = _offer(with_key, db_session)
    llm["reply"] = reply
    _run(db_session, app_id, llm, fake_queue)
    growth = with_key.get(f"{BASE}/{app_id}").json()["career_growth"]
    assert growth["status"] == "failed" and growth["error"] and growth["score"] is None


def test_an_unreachable_model_fails_the_assessment(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session)
    llm["status"] = 500
    _run(db_session, app_id, llm, fake_queue)
    assert with_key.get(f"{BASE}/{app_id}").json()["career_growth"]["status"] == "failed"


def test_a_superseded_run_is_dropped(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session)
    application = db_session.get(Application, app_id)
    assert assess(db_session, application, llm["service"], "some-older-job") is None
    db_session.expire_all()
    assert db_session.get(Application, app_id).career_growth["status"] == "queued"


def test_a_changed_work_history_outdates_it_and_it_can_be_reassessed(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session)
    _run(db_session, app_id, llm, fake_queue)
    db_session.add(WorkHistoryEntry(date_start=date(2022, 1, 1), employer="Beta", role="Lead", tech=["Go"]))
    db_session.commit()

    growth = with_key.get(f"{BASE}/{app_id}").json()["career_growth"]
    assert growth["outdated"] is True and growth["score"] == 8

    res = with_key.post(f"{BASE}/{app_id}/career-growth")
    assert res.status_code == 202
    growth = res.json()["career_growth"]
    # Queued again, the earlier result still shown meanwhile.
    assert growth["status"] == "queued" and growth["score"] == 8 and growth["outdated"] is True
    assert len(_jobs(fake_queue)) == 2

    llm["reply"] = {**REPLY, "score": 6, "verdict": "Step up"}
    _run(db_session, app_id, llm, fake_queue)
    growth = with_key.get(f"{BASE}/{app_id}").json()["career_growth"]
    assert (growth["status"], growth["score"], growth["outdated"]) == ("done", 6, False)
    assert '"employer": "Beta"' in llm["prompts"][-1]


def test_opening_any_application_queues_one_assessment(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session, states=("APPLIED",))
    url = f"{BASE}/{app_id}/career-growth"
    for _ in range(2):
        res = with_key.post(url, params={"if_needed": True})
        assert res.status_code == 202 and res.json()["career_growth"]["status"] == "queued"
    assert len(_jobs(fake_queue)) == 1

    # One already made stays, also when it failed: only the user asks again.
    llm["status"] = 500
    _run(db_session, app_id, llm, fake_queue)
    assert with_key.post(url, params={"if_needed": True}).json()["career_growth"]["status"] == "failed"
    assert len(_jobs(fake_queue)) == 1
    assert with_key.post(url).json()["career_growth"]["status"] == "queued"
    assert len(_jobs(fake_queue)) == 2


def test_opening_an_application_reassesses_only_an_outdated_result(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session)
    url = f"{BASE}/{app_id}/career-growth"
    _run(db_session, app_id, llm, fake_queue)
    assert with_key.post(url, params={"if_needed": True}).json()["career_growth"]["status"] == "done"
    assert len(_jobs(fake_queue)) == 1

    db_session.add(WorkHistoryEntry(date_start=date(2022, 1, 1), employer="Beta", role="Lead", tech=["Go"]))
    db_session.commit()
    for _ in range(2):
        growth = with_key.post(url, params={"if_needed": True}).json()["career_growth"]
        assert growth["status"] == "queued" and growth["score"] == 8
    assert len(_jobs(fake_queue)) == 2


def test_technologies_are_matched_against_the_work_history(client, db_session):
    app_id = _offer(client, db_session)
    assert client.get(f"{BASE}/{app_id}").json()["technologies"] is None  # not extracted

    application = db_session.get(Application, app_id)
    application.job_parse_result.technologies = [
        {"name": "Python", "key": "python"},
        {"name": "React.js", "key": "react"},
        {"name": "Kafka", "key": "kafka"},
    ]
    db_session.add(WorkHistoryEntry(date_start=date(2021, 1, 1), employer="Beta", role="Dev", tech=["python", "React"]))
    # A position that has not started yet is not experience.
    db_session.add(WorkHistoryEntry(date_start=date(2999, 1, 1), employer="Gamma", role="Dev", tech=["Kafka"]))
    db_session.commit()

    tech = client.get(f"{BASE}/{app_id}").json()["technologies"]
    assert tech == {"matched": ["Python", "React.js"], "missing": ["Kafka"]}


def test_courses_and_entries_kept_out_of_the_cv_count_toward_the_technology_match(client, db_session):
    app_id = _offer(client, db_session)
    application = db_session.get(Application, app_id)
    application.job_parse_result.technologies = [
        {"name": "Python", "key": "python"},
        {"name": "React", "key": "react"},
        {"name": "Kafka", "key": "kafka"},
    ]
    db_session.add_all(
        [
            WorkHistoryEntry(
                date_start=date(2021, 1, 1), employer="Own", role="Side project", tech=["python"], exclude_from_cv=True
            ),
            WorkHistoryEntry(
                kind=WorkHistoryEntry.KIND_CERTIFICATE,
                date_start=date(2025, 1, 1),
                employer="",
                role="React course",
                tech=["React"],
                exclude_from_cv=True,
            ),
        ]
    )
    db_session.commit()

    tech = client.get(f"{BASE}/{app_id}").json()["technologies"]
    assert tech == {"matched": ["Python", "React"], "missing": ["Kafka"]}


def test_parse_reply_accepts_fenced_json_and_whole_floats():
    reply = '```json\n{"score": 7.0, "verdict": "Step up", "recommendation": "Recommended: yes."}\n```'
    assert parse_reply(reply) == {"score": 7, "verdict": "Step up", "recommendation": "Recommended: yes."}
    assert parse_reply('{"score": true, "verdict": "Step up", "recommendation": "x"}') is None


def test_parse_reply_accepts_the_overemployment_verdict():
    reply = '{"score": 4, "verdict": "overemployment opportunity", "recommendation": "Recommended as a second role: x."}'
    assert parse_reply(reply) == {
        "score": 4,
        "verdict": "Overemployment opportunity",
        "recommendation": "Recommended as a second role: x.",
    }


def test_the_prompt_asks_about_a_secondary_role(with_key, db_session, fake_queue, llm):
    app_id = _offer(with_key, db_session)
    _run(db_session, app_id, llm, fake_queue)
    assert '"Overemployment opportunity"' in llm["prompts"][-1]
    assert "Recommended as a second" in llm["prompts"][-1]
