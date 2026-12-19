from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app.api.routes.jobs import relevance
from app.models import (
    Application,
    CandidateProfile,
    Company,
    Job,
    JobEvaluation,
    JobParseResult,
    ScrapeRun,
    WorkHistoryEntry,
)
from app.services.candidate_profile import _work_history_payload, work_history_id
from app.services.companies import company_key
from tests.conftest import ensure_source


def seed(db_session, n: int) -> ScrapeRun:
    run = ScrapeRun(status="finished", new_count=n, scraped_count=n)
    db_session.add(run)
    skillshot, other = ensure_source(db_session, "skillshot"), ensure_source(db_session, "other")
    for i in range(n):
        db_session.add(
            Job(
                link=f"https://example.com/jobs/{i}",
                source=skillshot if i % 2 == 0 else other,
                html="<html></html>" if i % 3 == 0 else None,
                scrape_run=run,
            )
        )
    db_session.commit()
    return run


def seed_evaluated(db_session, n: int) -> tuple[CandidateProfile, CandidateProfile]:
    """``n`` jobs, all parsed, scored against an old and a new profile. Job ``i`` scores
    ``i / n`` against the new profile and ``0.5`` against the old one. The last job is
    parsed but not evaluated at all."""
    seed(db_session, n)
    old = CandidateProfile(content="old")
    new = CandidateProfile(content="new")
    db_session.add_all([old, new])
    db_session.flush()
    jobs = db_session.query(Job).order_by(Job.id).all()
    for i, job in enumerate(jobs):
        name = f"Company {i}"
        company = Company(name=name, id=company_key(name))
        parsed = JobParseResult(job=job, title=f"Title {i}", company=company, description=f"Desc {i}")
        db_session.add(parsed)
        db_session.flush()
        if i < n - 1:
            db_session.add(
                JobEvaluation(
                    job_parse_result_id=parsed.id,
                    candidate_profile_id=old.id,
                    match_probability=0.5,
                    model="m",
                )
            )
            db_session.add(
                JobEvaluation(
                    job_parse_result_id=parsed.id,
                    candidate_profile_id=new.id,
                    match_probability=i / n,
                    model="m",
                )
            )
    db_session.commit()
    return old, new


# --- evaluated jobs -------------------------------------------------------------------


def _evaluated_jobs(client) -> list[dict]:
    """Every scored job: the inbox plus the feed (everything not in the inbox)."""
    inbox = client.get("/api/jobs/inbox").json()["items"]
    return inbox + client.get("/api/jobs/feed", params={"limit": 200}).json()["items"]


def test_lists_include_parsed_details_and_the_newest_score(client, db_session):
    _, new = seed_evaluated(db_session, 5)

    items = {item["id"]: item for item in _evaluated_jobs(client)}
    assert sorted(items) == [1, 2, 3, 4]  # the last job is not scored
    first = items[4]
    assert first["title"] == "Title 3"
    assert first["company"] == "Company 3"
    assert first["link"] == "https://example.com/jobs/3"
    assert first["has_html"] is True
    assert items[2]["has_html"] is False
    assert first["evaluation"]["match_probability"] == 3 / 5
    assert first["evaluation"]["relevance"] == 0  # exactly at the default 0.6 threshold
    assert "description" not in first
    assert "html" not in first
    assert all(item["evaluation"]["candidate_profile_id"] == new.id for item in items.values())


def test_found_at_is_the_sync_that_brought_the_job_in(client, db_session):
    seed_evaluated(db_session, 3)
    db_session.query(ScrapeRun).one().started_at = datetime(2026, 11, 2, 8, 30, tzinfo=UTC)
    by_hand = db_session.get(Job, 2)
    by_hand.scrape_run = None
    parsed = db_session.execute(select(JobParseResult).filter_by(job_id=2)).scalar_one()
    parsed.parsed_at = datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
    db_session.commit()

    found = {item["id"]: item["found_at"][:16] for item in _evaluated_jobs(client)}
    assert found == {1: "2026-11-02T08:30", 2: "2026-11-05T09:00"}


def test_job_html_is_not_loaded_with_the_row(db_session):
    """``Job.html`` holds whole pages: lists read ``has_html`` (computed in SQL) instead."""
    seed(db_session, 2)
    db_session.expunge_all()
    with_html, without = db_session.scalars(select(Job).order_by(Job.id)).all()
    assert "html" not in with_html.__dict__
    assert (with_html.has_html, without.has_html) == (True, False)
    assert with_html.html == "<html></html>"  # still there when asked for


def test_get_job_returns_description_and_latest_evaluation(client, db_session):
    _, new = seed_evaluated(db_session, 3)

    body = client.get("/api/jobs/2").json()
    assert body["description"] == "Desc 1"
    assert body["evaluation"]["candidate_profile_id"] == new.id
    assert body["evaluation"]["match_probability"] == 1 / 3
    assert body["evaluation"]["model"] == "m"
    assert body["company"] == "Company 1"
    assert body["company_id"] is not None and body["company_tag"] is None

    unscored = client.get("/api/jobs/3").json()  # parsed, only scored against the old profile
    assert unscored["description"] == "Desc 2"
    assert unscored["evaluation"] is None

    assert client.get("/api/jobs/999").status_code == 404


def test_get_job_lists_detected_technologies(client, db_session):
    seed_evaluated(db_session, 3)
    parsed = db_session.execute(select(JobParseResult).filter_by(job_id=2)).scalar_one()
    assert client.get("/api/jobs/2").json()["technologies"] == []  # extraction did not run

    parsed.technologies = [{"name": "React", "key": "react"}, {"name": "Node.js", "key": "nodejs"}]
    db_session.commit()
    assert client.get("/api/jobs/2").json()["technologies"] == ["React", "Node.js"]
    assert "technologies" not in client.get("/api/jobs/feed").json()["items"][0]


def test_get_job_unparsed_is_404(client, db_session):
    seed(db_session, 1)
    assert client.get("/api/jobs/1").status_code == 404


# --- inbox / feed / decisions --------------------------------------------------------


def test_inbox_lists_undecided_relevant_jobs_newest_first(client, db_session):
    seed_evaluated(db_session, 10)  # new-profile scores 0.0 .. 0.8; threshold 0.6

    body = client.get("/api/jobs/inbox").json()
    assert body["count"] == 3
    # Newest job first, whatever the score; the client keeps shown rows in place.
    assert [i["evaluation"]["match_probability"] for i in body["items"]] == [0.8, 0.7, 0.6]
    ids = [i["id"] for i in body["items"]]
    assert ids == sorted(ids, reverse=True)
    assert all(i["decision"] is None for i in body["items"])

    feed = client.get("/api/jobs/feed").json()
    assert len(feed["items"]) == 6  # the rest, newest evaluation first
    ids = [i["evaluation"]["id"] for i in feed["items"]]
    assert ids == sorted(ids, reverse=True)
    assert feed["has_more"] is False


def test_inbox_includes_parsed_salary_and_work_mode(client, db_session):
    seed_evaluated(db_session, 10)
    top = db_session.query(JobParseResult).order_by(JobParseResult.id.desc()).offset(1).first()  # best score
    top.salary = {"min": 15000, "max": 20000, "currency": "PLN", "period": "month", "gross": True, "raw": "x"}
    top.work_mode = "remote"
    db_session.commit()

    items = client.get("/api/jobs/inbox").json()["items"]
    assert items[0]["work_mode"] == "remote"
    assert items[0]["salary"]["min"] == 15000 and items[0]["salary"]["currency"] == "PLN"
    assert items[-1]["salary"] is None and items[-1]["work_mode"] is None


def test_decisions_move_jobs_from_inbox_to_feed(client, db_session):
    seed_evaluated(db_session, 10)
    top = client.get("/api/jobs/inbox").json()["items"]

    rejected = client.put(f"/api/jobs/{top[0]['id']}/decision", json={"decision": "rejected"})
    assert rejected.status_code == 200
    assert rejected.json()["decision"] == "rejected"
    accepted = client.put(f"/api/jobs/{top[1]['id']}/decision", json={"decision": "accepted"})
    assert accepted.json()["decision"] == "accepted"

    inbox = client.get("/api/jobs/inbox").json()
    assert inbox["count"] == 1 and inbox["items"][0]["id"] == top[2]["id"]
    feed = client.get("/api/jobs/feed").json()["items"]
    decisions = {i["id"]: i["decision"] for i in feed}
    assert decisions[top[0]["id"]] == "rejected"
    assert decisions[top[1]["id"]] == "accepted"

    bad = client.put(f"/api/jobs/{top[2]['id']}/decision", json={"decision": "maybe"})
    assert bad.status_code == 422
    assert client.put("/api/jobs/999/decision", json={"decision": "rejected"}).status_code == 404


def test_clearing_a_decision_puts_the_job_back_in_the_inbox(client, db_session):
    seed_evaluated(db_session, 10)
    top = client.get("/api/jobs/inbox").json()["items"]

    client.put(f"/api/jobs/{top[0]['id']}/decision", json={"decision": "rejected"})
    # What POST /api/applications records: the application plus an "accepted" decision.
    parsed = db_session.scalar(select(JobParseResult).where(JobParseResult.job_id == top[1]["id"]))
    application = Application(job_parse_result=parsed)
    db_session.add(application)
    db_session.commit()
    client.put(f"/api/jobs/{top[1]['id']}/decision", json={"decision": "accepted"})
    assert client.get("/api/jobs/inbox").json()["count"] == 1

    cleared = client.delete(f"/api/jobs/{top[0]['id']}/decision")
    assert cleared.status_code == 200 and cleared.json()["decision"] is None
    # Undoing an accept: the application goes first, then the decision.
    assert client.delete(f"/api/applications/{application.id}").status_code == 204
    assert client.delete(f"/api/jobs/{top[1]['id']}/decision").status_code == 200

    inbox = client.get("/api/jobs/inbox").json()
    assert {i["id"] for i in inbox["items"]} == {j["id"] for j in top}
    # Idempotent, and 404 for an unknown job.
    assert client.delete(f"/api/jobs/{top[0]['id']}/decision").status_code == 200
    assert client.delete("/api/jobs/999/decision").status_code == 404


def test_filtered_out_company_keeps_its_jobs_out_of_the_inbox(client, db_session):
    seed_evaluated(db_session, 10)
    top = client.get("/api/jobs/inbox").json()["items"]
    assert all(i["company_filtered_out"] is False for i in top)
    company_id = top[0]["company_id"]

    assert client.patch(f"/api/companies/{company_id}", json={"filtered_out": True}).status_code == 200
    inbox = client.get("/api/jobs/inbox").json()
    assert inbox["count"] == 2
    assert [i["id"] for i in inbox["items"]] == [top[1]["id"], top[2]["id"]]
    assert client.get("/api/nav/counts").json()["jobs_inbox"] == 2
    feed = {i["id"]: i for i in client.get("/api/jobs/feed").json()["items"]}
    assert feed[top[0]["id"]]["company_filtered_out"] is True
    assert feed[top[0]["id"]]["evaluation"]["match_probability"] == top[0]["evaluation"]["match_probability"]

    client.patch(f"/api/companies/{company_id}", json={"filtered_out": False})
    assert client.get("/api/jobs/inbox").json()["count"] == 3


def test_excluded_work_mode_keeps_a_relevant_job_out_of_the_inbox(client, db_session):
    _, new = seed_evaluated(db_session, 10)
    top = client.get("/api/jobs/inbox").json()["items"]
    evaluation = (
        db_session.query(JobEvaluation)
        .filter_by(candidate_profile_id=new.id)
        .order_by(JobEvaluation.match_probability.desc())
        .first()
    )
    evaluation.work_mode_excluded = True
    db_session.commit()

    inbox = client.get("/api/jobs/inbox").json()
    assert inbox["count"] == len(top) - 1
    feed = {i["id"]: i for i in client.get("/api/jobs/feed").json()["items"]}
    excluded = feed[evaluation.job_parse_result.job_id]["evaluation"]
    assert (excluded["work_mode_excluded"], excluded["match_probability"]) == (True, evaluation.match_probability)


def test_excluded_location_keeps_a_relevant_job_out_of_the_inbox(client, db_session):
    _, new = seed_evaluated(db_session, 10)
    top = client.get("/api/jobs/inbox").json()["items"]
    assert all(i["evaluation"]["location_excluded"] is False for i in top)
    evaluation = (
        db_session.query(JobEvaluation)
        .filter_by(candidate_profile_id=new.id)
        .order_by(JobEvaluation.match_probability.desc())
        .first()
    )
    evaluation.location_probability = 0.1
    db_session.commit()

    inbox = client.get("/api/jobs/inbox").json()
    assert inbox["count"] == len(top) - 1
    feed = {i["id"]: i for i in client.get("/api/jobs/feed").json()["items"]}
    excluded = feed[evaluation.job_parse_result.job_id]["evaluation"]
    assert (excluded["location_excluded"], excluded["match_probability"]) == (True, evaluation.match_probability)


def test_feed_keyset_pagination_and_polling(client, db_session):
    seed_evaluated(db_session, 10)

    first = client.get("/api/jobs/feed", params={"limit": 4}).json()
    assert len(first["items"]) == 4 and first["has_more"] is True
    oldest = first["items"][-1]["id"]
    second = client.get("/api/jobs/feed", params={"limit": 4, "before": oldest}).json()
    assert len(second["items"]) == 2 and second["has_more"] is False
    assert all(i["id"] < oldest for i in second["items"])

    # Polling by evaluation id: nothing newer than the newest score seen, and paging from
    # the start (oldest score first) visits every feed row exactly once.
    shown = first["items"] + second["items"]
    assert client.get("/api/jobs/feed", params={"scored_after": _max_evaluation_id(shown)}).json()["items"] == []
    seen, cursor = [], 0
    while True:
        page = client.get("/api/jobs/feed", params={"scored_after": cursor, "limit": 4}).json()
        seen += [i["id"] for i in page["items"]]
        if not page["has_more"]:
            break
        cursor = page["items"][-1]["evaluation"]["id"]
    assert sorted(seen) == sorted(i["id"] for i in shown)


def _max_evaluation_id(items) -> int:
    return max(i["evaluation"]["id"] for i in items)


def _score(db_session, job_id: int, profile: CandidateProfile, probability: float = 0.1) -> JobEvaluation:
    parsed = db_session.query(JobParseResult).filter_by(job_id=job_id).one()
    evaluation = JobEvaluation(
        job_parse_result_id=parsed.id,
        candidate_profile_id=profile.id,
        match_probability=probability,
        model="m",
    )
    db_session.add(evaluation)
    db_session.commit()
    return evaluation


def test_rescored_job_keeps_its_place_and_is_polled_as_an_update(client, db_session):
    seed_evaluated(db_session, 6)
    latest = CandidateProfile(content="latest")
    db_session.add(latest)
    db_session.commit()
    before = client.get("/api/jobs/feed").json()["items"]
    cursor = _max_evaluation_id(before)
    # Re-score the oldest job in the feed (a newer evaluation than every other one).
    oldest_job = before[-1]
    rescored = _score(db_session, oldest_job["id"], latest)

    after = client.get("/api/jobs/feed").json()["items"]
    assert [i["id"] for i in after] == [i["id"] for i in before]
    assert after[-1]["evaluation"]["id"] == rescored.id
    # Polling returns it with the new score, despite its low job id.
    (update,) = client.get("/api/jobs/feed", params={"scored_after": cursor}).json()["items"]
    assert (update["id"], update["evaluation"]["id"]) == (oldest_job["id"], rescored.id)


def test_polling_returns_a_job_scored_after_newer_jobs(client, db_session):
    """A job added early but scored late (a backlog, a retried failure) has a lower id than
    the jobs already shown; polling must still return it."""
    seed(db_session, 4)
    profile = CandidateProfile(content="p")
    db_session.add(profile)
    jobs = db_session.query(Job).order_by(Job.id).all()
    db_session.add_all(JobParseResult(job=job, title=f"Title {job.id}") for job in jobs)
    db_session.commit()
    for job in jobs[1:]:
        _score(db_session, job.id, profile)
    shown = client.get("/api/jobs/feed").json()["items"]
    assert [i["id"] for i in shown] == [j.id for j in reversed(jobs[1:])]

    late = _score(db_session, jobs[0].id, profile)  # the lowest job id, scored last

    polled = client.get("/api/jobs/feed", params={"scored_after": _max_evaluation_id(shown)}).json()["items"]
    assert [(i["id"], i["evaluation"]["id"]) for i in polled] == [(jobs[0].id, late.id)]
    # In the feed it still sits by job id: last.
    assert client.get("/api/jobs/feed").json()["items"][-1]["id"] == jobs[0].id


def test_inbox_and_feed_without_profile(client, db_session):
    seed(db_session, 2)
    assert client.get("/api/jobs/inbox").json() == {
        "items": [], "count": 0, "candidate_profile_id": None, "current_profile_ids": [],
    }  # fmt: skip
    assert client.get("/api/jobs/feed").json() == {
        "items": [], "has_more": False, "candidate_profile_id": None,
    }  # fmt: skip


# --- raw scraped jobs -----------------------------------------------------------------


def test_get_raw_job_includes_html(client, db_session):
    seed(db_session, 1)
    body = client.get("/api/jobs/raw/1").json()
    assert body["html"] == "<html></html>"
    assert body["has_html"] is True
    assert client.get("/api/jobs/raw/999").status_code == 404


def test_relevance_maps_probability_around_threshold():
    assert relevance(0.6, 0.6) == 0
    assert relevance(1.0, 0.6) == 1
    assert relevance(0.0, 0.6) == -1
    assert relevance(0.8, 0.6) == pytest.approx(0.5)
    assert relevance(0.3, 0.6) == pytest.approx(-0.5)
    assert relevance(1.0, 1.0) == 0 and relevance(0.5, 1.0) == -0.5
    assert relevance(0.0, 0.0) == 0 and relevance(0.5, 0.0) == 0.5


def test_jobs_fall_back_to_the_newest_evaluation_of_an_older_profile(client, db_session):
    """A new profile only scores jobs evaluated since; the others keep their old score."""
    old, new = seed_evaluated(db_session, 3)
    last = db_session.query(JobParseResult).order_by(JobParseResult.id.desc()).first()
    db_session.add(
        JobEvaluation(
            job_parse_result_id=last.id,
            candidate_profile_id=old.id,
            match_probability=0.9,
            model="m",
        )
    )
    db_session.commit()

    items = _evaluated_jobs(client)
    assert len(items) == 3
    by_job = {item["id"]: item["evaluation"] for item in items}
    assert by_job[last.job_id]["candidate_profile_id"] == old.id
    assert all(e["candidate_profile_id"] == new.id for j, e in by_job.items() if j != last.job_id)

    detail = client.get(f"/api/jobs/{last.job_id}").json()
    assert detail["evaluation"]["candidate_profile_id"] == old.id


def _add_position(db_session, role: str) -> str:
    """Add a work history entry and return the resulting ``work_history_id``."""
    db_session.add(WorkHistoryEntry(date_start=date(2020, 1, 1), employer="Acme", role=role, tech=["python"]))
    db_session.commit()
    return work_history_id(_work_history_payload(db_session))


def _seed_outdated(db_session) -> tuple[JobParseResult, JobParseResult, CandidateProfile]:
    """``seed_evaluated`` with the old profile built from an earlier work history, the new
    one from the current one, and the last job scored against the old profile only.
    Returns (current job, outdated job, new profile)."""
    old, new = seed_evaluated(db_session, 3)
    old.work_history_id = _add_position(db_session, "Junior")
    new.work_history_id = _add_position(db_session, "Senior")
    parsed = db_session.query(JobParseResult).order_by(JobParseResult.id).all()
    db_session.add(
        JobEvaluation(
            job_parse_result_id=parsed[-1].id,
            candidate_profile_id=old.id,
            match_probability=0.9,
            model="m",
        )
    )
    db_session.commit()
    return parsed[0], parsed[-1], new


def test_evaluations_of_an_earlier_work_history_are_outdated(client, db_session):
    _, last, new = _seed_outdated(db_session)

    items = _evaluated_jobs(client)
    outdated = {item["id"]: item["evaluation"]["outdated"] for item in items}
    assert outdated.pop(last.job_id) is True
    assert not any(outdated.values())
    assert client.get(f"/api/jobs/{last.job_id}").json()["evaluation"]["outdated"] is True
    assert client.get("/api/jobs/inbox").json()["current_profile_ids"] == [new.id]


def test_editing_the_work_history_outdates_scores_before_a_new_profile_exists(client, db_session):
    """Profiles are generated lazily: right after a position is added no profile matches
    the work history yet, and every score is already outdated."""
    first, last, _ = _seed_outdated(db_session)
    _add_position(db_session, "Staff")

    items = _evaluated_jobs(client)
    assert items and all(item["evaluation"]["outdated"] for item in items)
    assert client.get(f"/api/jobs/{first.job_id}").json()["evaluation"]["outdated"] is True
    # Lets the Jobs tab flag rows it loaded before the edit without refetching them.
    assert client.get("/api/jobs/inbox").json()["current_profile_ids"] == []


def _rescore_jobs(fake_queue):
    return [j for j in fake_queue.jobs if j.func_name.endswith("rescore_parse_results")]


def test_rescore_enqueues_outdated_job(client, db_session, fake_queue):
    first, last, _ = _seed_outdated(db_session)

    res = client.post(f"/api/jobs/{last.job_id}/rescore")
    assert res.status_code == 202
    assert res.json()["job_id"] == last.job_id
    (rq_job,) = _rescore_jobs(fake_queue)
    assert rq_job.args == ([last.id],)

    # Already scored against the latest work history, or not a parsed job at all.
    assert client.post(f"/api/jobs/{first.job_id}/rescore").status_code == 409
    assert client.post("/api/jobs/99999/rescore").status_code == 404
    assert len(_rescore_jobs(fake_queue)) == 1


def test_rescore_recent_enqueues_the_task(client, fake_queue):
    res = client.post("/api/jobs/rescore-recent")
    assert res.status_code == 202
    (rq_job,) = [j for j in fake_queue.jobs if j.func_name.endswith("rescore_recent_jobs")]
    assert res.json() == {"rq_job_id": rq_job.id, "job_ids": []}


def test_rescore_recent_lists_the_newest_scored_jobs(client, db_session, fake_queue):
    seed_evaluated(db_session, 4)  # the newest job is parsed but not scored
    scored = [p.job_id for p in db_session.query(JobParseResult).order_by(JobParseResult.job_id.desc())][1:]
    res = client.post("/api/jobs/rescore-recent")
    assert res.json()["job_ids"] == scored


def test_embeddable_asks_the_scraper_about_the_job_link(client, db_session, scraper):
    seed(db_session, 1)
    job = db_session.scalars(select(Job)).one()
    job.link = "https://jobs.example/1"
    db_session.commit()
    url = f"/api/jobs/{job.id}/embeddable"

    assert client.get(url).json() == {"embeddable": False}
    scraper.embeddable_links.add(job.link)
    assert client.get(url).json() == {"embeddable": True}
    scraper.down = True
    assert client.get(url).json() == {"embeddable": False}


def test_embeddable_without_a_web_link(client, db_session, scraper):
    seed(db_session, 1)
    job = db_session.scalars(select(Job)).one()
    job.link = "manual:abc"
    db_session.commit()

    assert client.get(f"/api/jobs/{job.id}/embeddable").json() == {"embeddable": False}
    assert scraper.calls == []
    assert client.get("/api/jobs/9999/embeddable").status_code == 404
