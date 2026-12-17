import importlib
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fakeredis import FakeStrictRedis
from sqlalchemy import select

from app import models
from app.config import Settings, get_settings
from app.db import session_factory
from app.queue import TenantQueue, feed_queue_for
from app.services.openrouter import OpenRouterService
from tests.conftest import ensure_source

evaluate_task = importlib.import_module("app.tasks.evaluate.evaluate")


def _decision(probability, *, model="typesafe/jev-1.14", gen_id="gen-dec-1"):
    return {
        "id": gen_id,
        "model": model,
        "answers": {"is_match": {"type": "noul", "noul": probability}},
        "usage": {"input_tokens": 100, "output_tokens": 0, "cost": 0.001},
    }


@pytest.fixture
def requests_seen():
    return []


@pytest.fixture
def task_engine(engine, monkeypatch, requests_seen):
    """Redirect the task to the temporary database and a mocked OpenRouter."""
    monkeypatch.setattr(evaluate_task, "session_factory", lambda: session_factory(engine))
    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    state = {"handler": lambda req: httpx.Response(200, json=_decision(0.5))}

    def _handle(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request)
        return state["handler"](request)

    def make_service(session, _settings=None, **_kwargs):
        return OpenRouterService(session, settings, transport=httpx.MockTransport(_handle))

    monkeypatch.setattr(evaluate_task, "OpenRouterService", make_service)
    engine.set_handler = lambda handler: state.__setitem__("handler", handler)
    return engine


def _seed(engine, *, profiles=("Senior Unity developer",), jobs=2) -> dict:
    with session_factory(engine)() as session:
        profile_ids = []
        for content in profiles:
            profile = models.CandidateProfile(content=content)
            session.add(profile)
            session.flush()
            profile_ids.append(profile.id)
        parsed_ids = []
        acme = models.Company(name="ACME", id="acme")
        session.add(acme)
        for i in range(jobs):
            job = models.Job(link=f"https://example.com/jobs/{i}", source=ensure_source(session))
            parsed = models.JobParseResult(job=job, title=f"Job {i}", company=acme, description=f"Needs Unity {i}")
            session.add_all([job, parsed])
            session.flush()
            parsed_ids.append(parsed.id)
        session.commit()
        return {"profile_ids": profile_ids, "parsed_ids": parsed_ids}


def test_evaluate_pending_jobs_scores_every_unevaluated_job(task_engine, requests_seen):
    seeded = _seed(task_engine)
    scores = iter([0.91, 0.12])
    task_engine.set_handler(lambda req: httpx.Response(200, json=_decision(next(scores))))

    result = evaluate_task.evaluate_pending_jobs()

    assert result["candidate_profile_id"] == seeded["profile_ids"][0]
    assert result["pending"] == 2
    assert result["evaluated"] == 2
    assert result["failed"] == 0
    assert [e["match_probability"] for e in result["evaluations"]] == [0.91, 0.12]
    assert len(requests_seen) == 2
    body = requests_seen[0].read()
    assert b"Senior Unity developer" in body and b"Needs Unity 0" in body

    with session_factory(task_engine)() as session:
        rows = session.scalars(select(models.JobEvaluation).order_by(models.JobEvaluation.id)).all()
        pairs = [(r.job_parse_result_id, r.candidate_profile_id, r.match_probability) for r in rows]
        assert pairs == [
            (seeded["parsed_ids"][0], seeded["profile_ids"][0], 0.91),
            (seeded["parsed_ids"][1], seeded["profile_ids"][0], 0.12),
        ]
        assert all(r.model == "typesafe/jev-1.14" for r in rows)
        usage = session.scalars(select(models.OpenRouterUsage)).all()
        assert [(u.source, u.kind, u.model, u.calls) for u in usage] == [
            ("tasks.evaluate", "decision", "typesafe/jev-1.14", 2)
        ]


def test_evaluate_pending_jobs_skips_evaluated_and_uses_latest_profile(task_engine, requests_seen):
    seeded = _seed(task_engine, profiles=("old profile", "new profile"), jobs=2)
    old_id, new_id = seeded["profile_ids"]
    with session_factory(task_engine)() as session:
        # Evaluated against the old profile only -> still pending for the new one.
        session.add(
            models.JobEvaluation(
                job_parse_result_id=seeded["parsed_ids"][0],
                candidate_profile_id=old_id,
                match_probability=0.3,
            )
        )
        # Already evaluated against the new profile -> skipped.
        session.add(
            models.JobEvaluation(
                job_parse_result_id=seeded["parsed_ids"][1],
                candidate_profile_id=new_id,
                match_probability=0.7,
            )
        )
        session.commit()

    result = evaluate_task.evaluate_pending_jobs()

    assert result["candidate_profile_id"] == new_id
    assert result["pending"] == 1
    assert result["evaluated"] == 1
    assert result["evaluations"][0]["job_parse_result_id"] == seeded["parsed_ids"][0]
    assert len(requests_seen) == 1
    assert b"new profile" in requests_seen[0].read()

    # Nothing left to do on the next run.
    assert evaluate_task.evaluate_pending_jobs()["pending"] == 0
    assert len(requests_seen) == 1


def test_evaluate_pending_jobs_continues_after_a_failed_call(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=3)
    responses = iter(
        [
            httpx.Response(200, json=_decision(0.8)),
            httpx.Response(502, json={"error": {"message": "provider down"}}),
            httpx.Response(200, json=_decision(0.2)),
        ]
    )
    task_engine.set_handler(lambda req: next(responses))

    result = evaluate_task.evaluate_pending_jobs()

    assert result["pending"] == 3
    assert result["evaluated"] == 2
    assert result["failed"] == 1
    assert [e["job_parse_result_id"] for e in result["evaluations"]] == [
        seeded["parsed_ids"][0],
        seeded["parsed_ids"][2],
    ]
    with session_factory(task_engine)() as session:
        assert (
            session.scalar(
                select(models.JobEvaluation).where(models.JobEvaluation.job_parse_result_id == seeded["parsed_ids"][1])
            )
            is None
        )
        failed = session.scalars(select(models.OpenRouterUsage).where(models.OpenRouterUsage.status == "failed")).all()
        assert sum(u.calls for u in failed) == 1


def test_evaluate_pending_jobs_is_idempotent_for_a_pair(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=1)

    first = evaluate_task.evaluate_pending_jobs()
    second = evaluate_task.evaluate_pending_jobs()

    assert first["evaluated"] == 1
    assert second == {
        "candidate_profile_id": seeded["profile_ids"][0],
        "pending": 0,
        "evaluated": 0,
        "failed": 0,
        "skipped": 0,
        "evaluations": [],
    }
    assert len(requests_seen) == 1
    with session_factory(task_engine)() as session:
        assert len(session.scalars(select(models.JobEvaluation)).all()) == 1


def test_evaluate_pending_jobs_discards_duplicate_from_concurrent_run(task_engine, requests_seen):
    """A row inserted by another run between selection and commit is kept, ours dropped."""
    seeded = _seed(task_engine, jobs=1)
    parsed_id, profile_id = seeded["parsed_ids"][0], seeded["profile_ids"][0]

    def race(request):
        with session_factory(task_engine)() as other:
            other.add(
                models.JobEvaluation(
                    job_parse_result_id=parsed_id,
                    candidate_profile_id=profile_id,
                    match_probability=0.42,
                )
            )
            other.commit()
        return httpx.Response(200, json=_decision(0.99))

    task_engine.set_handler(race)

    result = evaluate_task.evaluate_pending_jobs()

    assert result["pending"] == 1
    assert result["evaluated"] == 0
    assert result["skipped"] == 1
    assert result["evaluations"] == []
    with session_factory(task_engine)() as session:
        rows = session.scalars(select(models.JobEvaluation)).all()
        assert [(r.job_parse_result_id, r.match_probability) for r in rows] == [(parsed_id, 0.42)]
        # The OpenRouter call itself is still counted.
        assert session.scalar(select(models.OpenRouterUsage)).status == "ok"


def test_evaluate_parse_results_scores_only_given_ids(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=3)
    wanted = seeded["parsed_ids"][1]

    result = evaluate_task.evaluate_parse_results([wanted])

    assert result["pending"] == 1
    assert [e["job_parse_result_id"] for e in result["evaluations"]] == [wanted]
    assert len(requests_seen) == 1
    # Calling again for the same job is a no-op; the other two are still pending.
    assert evaluate_task.evaluate_parse_results([wanted])["pending"] == 0
    assert evaluate_task.evaluate_parse_results([])["pending"] == 0
    assert evaluate_task.evaluate_pending_jobs()["pending"] == 2


class Clock:
    """A fake ``time``: ``sleep`` moves ``now`` on and is recorded."""

    def __init__(self) -> None:
        self.t = 1000.0
        self.slept: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


@pytest.fixture
def main_queue(monkeypatch):
    queue = TenantQueue("jobs", connection=FakeStrictRedis())
    monkeypatch.setattr(evaluate_task, "get_queue", lambda: queue)
    return queue


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(evaluate_task, "_now", c.now)
    monkeypatch.setattr(evaluate_task, "_sleep", c.sleep)
    return c


def test_evaluate_feed_job_scores_that_one_job(task_engine, requests_seen, main_queue, clock):
    wanted = _seed(task_engine, jobs=2)["parsed_ids"][0]

    result = evaluate_task.evaluate_feed_job(wanted)

    assert [e["job_parse_result_id"] for e in result["evaluations"]] == [wanted]
    assert evaluate_task.evaluate_feed_job(wanted)["pending"] == 0


def test_feed_evaluations_start_one_interval_apart(main_queue, clock):
    assert evaluate_task.wait_for_turn(main_queue) and clock.slept == []
    clock.t += 2.0  # the first one took 2 s
    assert evaluate_task.wait_for_turn(main_queue)
    assert clock.t == pytest.approx(1006.0)  # started 6 s (the default interval) after the first
    assert max(clock.slept) <= evaluate_task.TURN_POLL_SECONDS


def test_pacing_off_with_a_zero_interval(main_queue, clock, monkeypatch):
    monkeypatch.setenv("FEED_EVALUATION_INTERVAL_SECONDS", "0")
    get_settings.cache_clear()
    try:
        assert all(evaluate_task.wait_for_turn(main_queue) for _ in range(3))
        assert clock.slept == []
    finally:
        get_settings.cache_clear()


def test_a_waiting_feed_evaluation_steps_aside_for_another_task(task_engine, requests_seen, main_queue, clock):
    wanted = _seed(task_engine, jobs=1)["parsed_ids"][0]
    assert evaluate_task.wait_for_turn(main_queue)  # an earlier feed evaluation took the turn
    main_queue.enqueue(print, "a CV")

    result = evaluate_task.evaluate_feed_job(wanted)

    assert requests_seen == []  # not scored yet
    again = feed_queue_for(main_queue).jobs
    assert [j.id for j in again] == [result["deferred"]]
    assert again[0].func_name == "app.tasks.evaluate.evaluate.evaluate_feed_job"
    assert again[0].args == (wanted,)


def test_jobs_parsed_over_a_week_ago_are_not_evaluated(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=3)
    stale, fresh, borderline = seeded["parsed_ids"]
    now = datetime.now(UTC)
    with session_factory(task_engine)() as session:
        session.get(models.JobParseResult, stale).parsed_at = now - timedelta(days=8)
        session.get(models.JobParseResult, fresh).parsed_at = now - timedelta(days=1)
        session.get(models.JobParseResult, borderline).parsed_at = now - timedelta(days=6, hours=23)
        session.commit()

    result = evaluate_task.evaluate_pending_jobs()

    assert [e["job_parse_result_id"] for e in result["evaluations"]] == [fresh, borderline]
    assert len(requests_seen) == 2
    # Asking for the stale one explicitly does not evaluate it either.
    assert evaluate_task.evaluate_parse_results([stale])["pending"] == 0
    assert len(requests_seen) == 2


def test_failed_call_is_recorded_and_retried_only_after_backoff(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=1)
    parsed_id, profile_id = seeded["parsed_ids"][0], seeded["profile_ids"][0]
    task_engine.set_handler(lambda req: httpx.Response(502, json={"error": {"message": "provider down"}}))

    assert evaluate_task.evaluate_pending_jobs()["failed"] == 1
    with session_factory(task_engine)() as session:
        failure = session.scalar(select(models.JobEvaluationFailure))
        assert (failure.job_parse_result_id, failure.candidate_profile_id) == (
            parsed_id,
            profile_id,
        )
        assert failure.attempts == 1
        assert "provider down" in failure.last_error
        first_backoff = failure.next_attempt_at - failure.last_attempt_at
        assert first_backoff == timedelta(seconds=Settings().evaluate_retry_backoff_seconds)

    # Still inside the backoff window: nothing is retried, by either entry point.
    assert evaluate_task.evaluate_pending_jobs()["pending"] == 0
    assert evaluate_task.evaluate_parse_results([parsed_id])["pending"] == 0
    assert len(requests_seen) == 1

    # Once the window has passed the job is retried and the backoff doubles.
    with session_factory(task_engine)() as session:
        failure = session.scalar(select(models.JobEvaluationFailure))
        failure.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    assert evaluate_task.evaluate_pending_jobs()["failed"] == 1
    assert len(requests_seen) == 2
    with session_factory(task_engine)() as session:
        failure = session.scalar(select(models.JobEvaluationFailure))
        assert failure.attempts == 2
        assert failure.next_attempt_at - failure.last_attempt_at == 2 * first_backoff


def test_successful_retry_clears_the_failure_row(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=1)
    parsed_id = seeded["parsed_ids"][0]
    task_engine.set_handler(lambda req: httpx.Response(502, json={"error": "nope"}))
    evaluate_task.evaluate_pending_jobs()
    with session_factory(task_engine)() as session:
        failure = session.scalar(select(models.JobEvaluationFailure))
        failure.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()

    task_engine.set_handler(lambda req: httpx.Response(200, json=_decision(0.6)))
    result = evaluate_task.evaluate_parse_results([parsed_id])

    assert result["evaluated"] == 1
    with session_factory(task_engine)() as session:
        assert session.scalar(select(models.JobEvaluationFailure)) is None
        assert session.scalar(select(models.JobEvaluation)).match_probability == 0.6


def test_pair_is_given_up_after_max_attempts(task_engine, requests_seen, monkeypatch):
    seeded = _seed(task_engine, jobs=1)
    parsed_id, profile_id = seeded["parsed_ids"][0], seeded["profile_ids"][0]
    monkeypatch.setattr(evaluate_task, "get_settings", lambda: Settings(cors_origins=[], evaluate_max_attempts=2))
    with session_factory(task_engine)() as session:
        session.add(
            models.JobEvaluationFailure(
                job_parse_result_id=parsed_id,
                candidate_profile_id=profile_id,
                attempts=2,
                next_attempt_at=datetime.now(UTC) - timedelta(days=1),
            )
        )
        session.commit()

    assert evaluate_task.evaluate_pending_jobs()["pending"] == 0
    assert evaluate_task.evaluate_parse_results([parsed_id])["pending"] == 0
    assert requests_seen == []


def test_evaluate_pending_jobs_respects_limit(task_engine, requests_seen):
    _seed(task_engine, jobs=3)

    result = evaluate_task.evaluate_pending_jobs(limit=2)

    assert result["pending"] == 2
    assert result["evaluated"] == 2
    assert len(requests_seen) == 2


def test_evaluate_without_work_history_scores_jobs_zero(task_engine, requests_seen):
    """No work history and no profile: every job is still scored (0, no OpenRouter call)
    against a placeholder profile, so it is listed on the Jobs tab."""
    seeded = _seed(task_engine, profiles=(), jobs=2)

    result = evaluate_task.evaluate_pending_jobs()

    assert result["evaluated"] == 2
    assert [e["match_probability"] for e in result["evaluations"]] == [0.0, 0.0]
    assert requests_seen == []
    with session_factory(task_engine)() as session:
        profiles = session.scalars(select(models.CandidateProfile)).all()
        assert [(p.content, p.work_history_id) for p in profiles] == [("", None)]
        rows = session.scalars(select(models.JobEvaluation)).all()
        assert sorted(r.job_parse_result_id for r in rows) == sorted(seeded["parsed_ids"])
        assert all(r.candidate_profile_id == profiles[0].id and r.model is None for r in rows)

    # A later run reuses the placeholder rather than adding another one.
    assert evaluate_task.evaluate_parse_results(seeded["parsed_ids"])["pending"] == 0
    with session_factory(task_engine)() as session:
        assert len(session.scalars(select(models.CandidateProfile)).all()) == 1


def _chat_or_decision(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/chat/completions"):
        return httpx.Response(
            200,
            json={
                "id": "gen-chat-1",
                "model": "test/model",
                "choices": [{"message": {"role": "assistant", "content": "Generated profile"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.001},
            },
        )
    return httpx.Response(200, json=_decision(0.5))


def _add_work_history(engine, role="Dev"):
    from datetime import date

    with session_factory(engine)() as session:
        session.add(models.WorkHistoryEntry(date_start=date(2020, 1, 1), employer="Acme", role=role, tech=["python"]))
        session.commit()


def test_evaluate_generates_profile_lazily(task_engine, requests_seen):
    _seed(task_engine, profiles=(), jobs=1)
    _add_work_history(task_engine)
    task_engine.set_handler(_chat_or_decision)

    result = evaluate_task.evaluate_pending_jobs()

    with session_factory(task_engine)() as session:
        profile = session.scalars(select(models.CandidateProfile)).one()
    assert profile.content == "Generated profile"
    assert profile.work_history_id
    assert result["candidate_profile_id"] == profile.id
    assert result["evaluated"] == 1

    # Unchanged work history: the profile is reused, no new chat call.
    evaluate_task.evaluate_pending_jobs()
    chats = [r for r in requests_seen if r.url.path.endswith("/chat/completions")]
    assert len(chats) == 1


def test_evaluate_regenerates_stale_profile(task_engine):
    seeded = _seed(task_engine, jobs=1)  # manual profile, no work_history_id
    _add_work_history(task_engine)
    task_engine.set_handler(_chat_or_decision)

    result = evaluate_task.evaluate_pending_jobs()

    assert result["candidate_profile_id"] != seeded["profile_ids"][0]
    assert result["evaluated"] == 1


def test_rescore_ignores_parse_age_and_failure_backoff(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=2)
    stale, failing = seeded["parsed_ids"]
    profile_id = seeded["profile_ids"][0]
    now = datetime.now(UTC)
    with session_factory(task_engine)() as session:
        session.get(models.JobParseResult, stale).parsed_at = now - timedelta(days=30)
        session.add(
            models.JobEvaluationFailure(
                job_parse_result_id=failing,
                candidate_profile_id=profile_id,
                attempts=Settings().evaluate_max_attempts,
                next_attempt_at=now + timedelta(hours=1),
            )
        )
        session.commit()
    assert evaluate_task.evaluate_parse_results([stale, failing])["pending"] == 0

    result = evaluate_task.rescore_parse_results([stale, failing])

    assert [e["job_parse_result_id"] for e in result["evaluations"]] == [stale, failing]
    assert len(requests_seen) == 2
    with session_factory(task_engine)() as session:
        assert session.scalar(select(models.JobEvaluationFailure)) is None
    # Already scored against the latest profile: re-scoring again is a no-op.
    assert evaluate_task.rescore_parse_results([stale, failing])["pending"] == 0
    assert len(requests_seen) == 2


def _set_country(engine, country):
    with session_factory(engine)() as session:
        session.add(models.CandidateDetails(first_name="Jane", last_name="Doe", country=country))
        session.commit()


def _by_question(location, match):
    """Answer the location question with ``location`` and the skill-fit one with ``match``."""

    def handle(request):
        body = json.loads(request.content)
        if "accepts_location" in body["questions"]:
            assert body["state"]["candidate_country"] == "Poland"
            return httpx.Response(
                200, json={**_decision(0), "answers": {"accepts_location": {"type": "noul", "noul": location}}}
            )
        return httpx.Response(200, json=_decision(match))

    return handle


def test_location_check_runs_first_when_a_country_is_set(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=1)
    _set_country(task_engine, "Poland")
    task_engine.set_handler(_by_question(0.95, 0.8))

    result = evaluate_task.evaluate_pending_jobs()

    assert [e["match_probability"] for e in result["evaluations"]] == [0.8]
    assert len(requests_seen) == 2
    with session_factory(task_engine)() as session:
        row = session.scalars(select(models.JobEvaluation)).one()
        assert row.job_parse_result_id == seeded["parsed_ids"][0]
        assert (row.match_probability, row.location_probability) == (0.8, 0.95)
        sources = {u.source for u in session.scalars(select(models.OpenRouterUsage))}
        assert sources == {"tasks.evaluate", "tasks.evaluate.location"}


def test_job_not_accepting_the_country_is_still_scored(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    _set_country(task_engine, "Poland")
    task_engine.set_handler(_by_question(0.05, 0.9))

    result = evaluate_task.evaluate_pending_jobs()

    assert [e["match_probability"] for e in result["evaluations"]] == [0.9]
    assert len(requests_seen) == 2
    with session_factory(task_engine)() as session:
        row = session.scalars(select(models.JobEvaluation)).one()
        assert (row.match_probability, row.location_probability) == (0.9, 0.05)


def test_no_location_check_without_a_country(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    _set_country(task_engine, "  ")
    task_engine.set_handler(lambda req: httpx.Response(200, json=_decision(0.7)))

    evaluate_task.evaluate_pending_jobs()

    assert len(requests_seen) == 1
    with session_factory(task_engine)() as session:
        assert session.scalars(select(models.JobEvaluation)).one().location_probability is None


def _location_requests(requests_seen):
    return [r for r in requests_seen if b"accepts_location" in r.read()]


def test_location_answer_is_reused_for_a_new_profile(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    _set_country(task_engine, "Poland")
    task_engine.set_handler(_by_question(0.95, 0.8))
    evaluate_task.evaluate_pending_jobs()
    with session_factory(task_engine)() as session:
        newer = models.CandidateProfile(content="Senior Unity and Unreal developer")
        session.add(newer)
        session.commit()
        newer_id = newer.id

    result = evaluate_task.evaluate_pending_jobs()

    assert result["candidate_profile_id"] == newer_id
    assert len(requests_seen) == 3  # location once, skill fit twice
    assert len(_location_requests(requests_seen)) == 1
    with session_factory(task_engine)() as session:
        row = session.scalars(
            select(models.JobEvaluation).where(models.JobEvaluation.candidate_profile_id == newer_id)
        ).one()
        assert row.location_probability == 0.95


def test_location_answer_is_reused_across_growth_levels_but_not_countries(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    with session_factory(task_engine)() as session:
        session.add(models.CandidateDetails(country="Poland", growth_reach=2))
        session.commit()
    task_engine.set_handler(_by_question(0.95, 0.8))
    evaluate_task.evaluate_pending_jobs()

    with session_factory(task_engine)() as session:
        session.add(models.CandidateDetails(country="Poland", growth_reach=4))
        session.commit()
    assert evaluate_task.rescore_recent_jobs()["evaluated"] == 1
    assert len(_location_requests(requests_seen)) == 1

    def any_country(request):
        body = json.loads(request.content)
        if "accepts_location" in body["questions"]:
            return httpx.Response(200, json={**_decision(0), "answers": {"accepts_location": {"type": "noul", "noul": 0.1}}})
        return httpx.Response(200, json=_decision(0.8))

    task_engine.set_handler(any_country)
    with session_factory(task_engine)() as session:
        session.add(models.CandidateDetails(country="Brazil", growth_reach=4))
        session.commit()
    assert evaluate_task.rescore_recent_jobs()["evaluated"] == 1
    assert len(_location_requests(requests_seen)) == 2
    with session_factory(task_engine)() as session:
        assert session.scalars(select(models.JobEvaluation)).one().location_probability == 0.1


def _set_preferences(engine, *, growth_reach=2, work_modes=("remote", "hybrid", "office")):
    with session_factory(engine)() as session:
        session.add(models.CandidateDetails(growth_reach=growth_reach, work_modes=list(work_modes)))
        session.commit()


def _set_work_modes(engine, modes):
    with session_factory(engine)() as session:
        rows = session.scalars(select(models.JobParseResult).order_by(models.JobParseResult.id)).all()
        for row, mode in zip(rows, modes, strict=True):
            row.work_mode = mode
        session.commit()


def test_unchecked_work_mode_is_scored_and_flagged(task_engine, requests_seen):
    seeded = _seed(task_engine, jobs=3)
    _set_work_modes(task_engine, ["office", "remote", None])
    _set_preferences(task_engine, work_modes=["remote", "hybrid"])
    task_engine.set_handler(lambda req: httpx.Response(200, json=_decision(0.9)))

    result = evaluate_task.evaluate_pending_jobs()

    assert result["evaluated"] == 3
    # Every job is scored; the excluded one only carries the flag.
    assert len(requests_seen) == 3
    with session_factory(task_engine)() as session:
        rows = {r.job_parse_result_id: r for r in session.scalars(select(models.JobEvaluation))}
        office, remote, unknown = (rows[i] for i in seeded["parsed_ids"])
        assert (office.match_probability, office.work_mode_excluded) == (0.9, True)
        assert (remote.match_probability, remote.work_mode_excluded) == (0.9, False)
        assert (unknown.match_probability, unknown.work_mode_excluded) == (0.9, False)


def test_growth_reach_picks_the_question_and_is_stored(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    _set_preferences(task_engine, growth_reach=0)

    evaluate_task.evaluate_pending_jobs()

    body = json.loads(requests_seen[0].content)
    assert body["questions"] == evaluate_task.build_questions(0)
    assert "exact match" in body["questions"]["is_match"]["instructions"]
    with session_factory(task_engine)() as session:
        assert session.scalars(select(models.JobEvaluation)).one().growth_reach == 0


def test_without_saved_details_the_defaults_apply(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    _set_work_modes(task_engine, ["office"])

    evaluate_task.evaluate_pending_jobs()

    body = json.loads(requests_seen[0].content)
    assert body["questions"] == evaluate_task.build_questions(evaluate_task.DEFAULT_GROWTH_REACH)
    with session_factory(task_engine)() as session:
        row = session.scalars(select(models.JobEvaluation)).one()
        assert (row.growth_reach, row.work_mode_excluded) == (evaluate_task.DEFAULT_GROWTH_REACH, False)


def test_questions_differ_per_growth_level():
    texts = {evaluate_task.build_questions(level)["is_match"]["instructions"] for level in range(5)}
    assert len(texts) == 5
    assert evaluate_task.build_questions(9) == evaluate_task.build_questions(4)


def _by_growth(probabilities):
    """Answers the match question with ``probabilities[growth_reach]``."""

    def handler(request: httpx.Request) -> httpx.Response:
        questions = json.loads(request.content)["questions"]
        level = next(lvl for lvl in range(5) if evaluate_task.build_questions(lvl) == questions)
        return httpx.Response(200, json=_decision(probabilities[level]))

    return handler


def _scores(engine):
    with session_factory(engine)() as session:
        rows = session.scalars(select(models.JobEvaluation).order_by(models.JobEvaluation.job_parse_result_id))
        return [(r.match_probability, r.growth_reach, r.work_mode_excluded) for r in rows]


def test_rescore_recent_reuses_scores_of_earlier_settings(task_engine, requests_seen):
    _seed(task_engine, jobs=2)
    task_engine.set_handler(_by_growth({2: 0.4, 3: 0.8}))
    evaluate_task.evaluate_pending_jobs()
    with session_factory(task_engine)() as session:
        first_id = session.scalars(select(models.JobEvaluation.id)).first()
    assert len(requests_seen) == 2

    _set_preferences(task_engine, growth_reach=3)
    assert evaluate_task.rescore_recent_jobs()["evaluated"] == 2
    assert _scores(task_engine) == [(0.8, 3, False)] * 2
    assert len(requests_seen) == 4

    _set_preferences(task_engine, growth_reach=2)
    result = evaluate_task.rescore_recent_jobs()
    assert (result["evaluated"], result["cached"]) == (0, 2)
    assert _scores(task_engine) == [(0.4, 2, False)] * 2
    assert len(requests_seen) == 4  # back to earlier settings: no new calls

    assert evaluate_task.rescore_recent_jobs()["unchanged"] == 2
    with session_factory(task_engine)() as session:
        assert first_id in session.scalars(select(models.JobEvaluation.id)).all()  # updated in place


def test_rescore_recent_excludes_and_restores_work_modes_without_calls(task_engine, requests_seen):
    _seed(task_engine, jobs=2)
    _set_work_modes(task_engine, ["office", "remote"])
    task_engine.set_handler(lambda req: httpx.Response(200, json=_decision(0.7)))
    evaluate_task.evaluate_pending_jobs()
    assert len(requests_seen) == 2

    _set_preferences(task_engine, work_modes=["remote"])
    result = evaluate_task.rescore_recent_jobs()
    assert (result["cached"], result["unchanged"]) == (1, 1)
    assert _scores(task_engine) == [(0.7, 2, True), (0.7, 2, False)]  # the score stays

    _set_preferences(task_engine, work_modes=["remote", "office"])
    assert evaluate_task.rescore_recent_jobs()["cached"] == 1
    assert _scores(task_engine) == [(0.7, 2, False), (0.7, 2, False)]
    assert len(requests_seen) == 2


def test_rescore_recent_scores_an_old_work_mode_placeholder(task_engine, requests_seen):
    _seed(task_engine, jobs=1)
    _set_work_modes(task_engine, ["office"])
    _set_preferences(task_engine, work_modes=["remote"])
    task_engine.set_handler(lambda req: httpx.Response(200, json=_decision(0.7)))
    evaluate_task.evaluate_pending_jobs()
    with session_factory(task_engine)() as session:
        # As stored before excluded jobs were scored: a 0 without settings.
        row = session.scalars(select(models.JobEvaluation)).one()
        row.match_probability, row.settings_key = 0.0, None
        session.commit()

    assert evaluate_task.rescore_recent_jobs()["evaluated"] == 1
    assert _scores(task_engine) == [(0.7, 2, True)]


def test_rescore_recent_takes_only_the_newest_jobs(task_engine, requests_seen):
    _seed(task_engine, jobs=3)
    evaluate_task.evaluate_pending_jobs()
    _set_preferences(task_engine, growth_reach=4)

    assert evaluate_task.rescore_recent_jobs(limit=2)["evaluated"] == 2
    assert [growth for _, growth, _ in _scores(task_engine)] == [2, 4, 4]
