from datetime import UTC, date, datetime, timedelta

from tests.test_applications_api import BASE, seed_cv_inputs, seed_evaluation
from tests.test_jobs_api import seed_evaluated

URL = "/api/nav/counts"


def test_counts_are_zero_on_an_empty_database(client):
    assert client.get(URL).json() == {
        "jobs_inbox": 0,
        "applications": 0,
        "shortlisted": 0,
        "interviews": 0,
        "offers": 0,
        "work_history": 0,
        "employment": 0,
        "journal_overdue": 0,
        "application_bookmarks": [],
        "interview_bookmarks": [],
    }


def test_bookmarked_applications_are_listed(client, db_session):
    seed_cv_inputs(client, db_session)
    older, newer, _ = (
        client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, i).id}).json() for i in range(3)
    )

    def bookmark(application, value):
        return client.patch(f"{BASE}/{application['id']}", json={"bookmarked": value}).json()["bookmarked"]

    def bookmarks():
        return client.get(URL).json()["application_bookmarks"]

    assert older["bookmarked"] is False
    assert bookmarks() == []
    assert bookmark(older, True) is True
    assert bookmark(newer, True) is True
    assert bookmarks() == [
        {"application_id": a["id"], "job_title": a["job"]["title"], "company": a["job"]["company"]} for a in (newer, older)
    ]

    # Other edits leave the bookmark alone, and it goes with its application.
    assert client.patch(f"{BASE}/{older['id']}", json={"notes": "x"}).json()["bookmarked"] is True
    client.delete(f"{BASE}/{newer['id']}")
    assert [b["application_id"] for b in bookmarks()] == [older["id"]]
    assert bookmark(older, False) is False
    assert bookmarks() == []


def test_bookmarked_rounds_are_listed(client, db_session):
    seed_cv_inputs(client, db_session)
    app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, 0).id}).json()["id"]
    url = f"{BASE}/{app_id}"
    client.post(f"{url}/events", json={"status": "APPLIED"})
    entered = client.post(f"{url}/events", json={"status": "INTERVIEW"}).json()["events"][-1]["id"]
    first, second = (e["id"] for e in client.patch(url, json={"interview_rounds": 2}).json()["planned_events"])

    def bookmarks():
        return [(b["event_id"], b["number"], b["title"]) for b in client.get(URL).json()["interview_bookmarks"]]

    body = client.patch(f"{url}/events/{second}", json={"title": "Final", "bookmarked": True}).json()
    assert [e["bookmarked"] for e in body["planned_events"]] == [False, True]
    assert bookmarks() == [(second, 2, "Final")]
    assert client.get(URL).json()["interview_bookmarks"][0]["application_id"] == app_id

    # The bookmark follows its round: moved to another slot, then held.
    client.put(f"{url}/planned-order", json={"event_ids": [second, first]})
    assert bookmarks() == [(first, 1, "Final")]
    client.patch(f"{url}/events/{first}", json={"planned": False})
    assert bookmarks() == [(first, 1, "Final")]

    # Only rounds can be bookmarked, not the state that entered the interview stage.
    assert client.patch(f"{url}/events/{entered}", json={"bookmarked": True}).status_code == 422

    client.patch(f"{url}/events/{first}", json={"bookmarked": False})
    assert bookmarks() == []


def test_jobs_inbox_count_matches_the_inbox(client, db_session):
    seed_evaluated(db_session, 10)  # three jobs at or above the 0.6 threshold
    inbox = client.get("/api/jobs/inbox").json()
    assert client.get(URL).json()["jobs_inbox"] == inbox["count"] == 3

    client.put(f"/api/jobs/{inbox['items'][0]['id']}/decision", json={"decision": "rejected"})
    assert client.get(URL).json()["jobs_inbox"] == 2


def test_application_counts_follow_the_current_stage(client, db_session):
    seed_cv_inputs(client, db_session)

    def application(i, *states):
        evaluation = seed_evaluation(db_session, i)
        app_id = client.post(BASE, json={"job_evaluation_id": evaluation.id}).json()["id"]
        for key in states:
            assert client.post(f"{BASE}/{app_id}/events", json={"status": key}).status_code == 201
        return app_id

    application(0, "APPLIED")
    interview = application(1, "APPLIED", "INTERVIEW")
    application(2, "APPLIED", "INTERVIEW", "OFFER")
    shortlisted = application(3)

    counts = client.get(URL).json()
    assert (counts["applications"], counts["shortlisted"]) == (4, 1)
    assert (counts["interviews"], counts["offers"]) == (1, 1)
    # Applications are not inbox jobs.
    assert counts["jobs_inbox"] == 0

    client.post(f"{BASE}/{interview}/events", json={"status": "OFFER"})
    client.post(f"{BASE}/{shortlisted}/events", json={"status": "APPLIED"})
    counts = client.get(URL).json()
    assert (counts["shortlisted"], counts["interviews"], counts["offers"]) == (0, 0, 2)


def test_stage_counts_use_the_latest_held_event(client, db_session):
    """Planned rounds do not count as the current stage; an outcome does, even back-dated."""
    seed_cv_inputs(client, db_session)
    planned = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, 0).id}).json()["id"]
    client.post(f"{BASE}/{planned}/events", json={"status": "APPLIED"})
    client.post(f"{BASE}/{planned}/events", json={"status": "INTERVIEW"})
    client.patch(f"{BASE}/{planned}", json={"interview_rounds": 4})  # three more planned rounds
    assert client.post(f"{BASE}/{planned}/events", json={"status": "REJECTED"}).status_code == 201

    backdated = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, 1).id}).json()["id"]
    client.post(f"{BASE}/{backdated}/events", json={"status": "INTERVIEW"})
    past = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    client.post(f"{BASE}/{backdated}/events", json={"status": "OFFER", "occurred_at": past})

    counts = client.get(URL).json()
    assert (counts["applications"], counts["interviews"], counts["offers"]) == (2, 0, 1)
    # Same answer as the ORM's notion of the current state.
    keys = [client.get(f"{BASE}/{i}").json()["status"]["key"] for i in (planned, backdated)]
    assert keys == ["REJECTED", "OFFER"]


def test_work_history_count(client):
    entry = {"kind": "job", "date_start": "2020-01-01", "employer": "Acme", "role": "Engineer", "tech": []}
    created = client.post("/api/work-history", json=entry)
    assert created.status_code == 201, created.text
    assert client.get(URL).json()["work_history"] == 1

    client.delete(f"/api/work-history/{created.json()['id']}")
    assert client.get(URL).json()["work_history"] == 0


def test_employment_counts_current_started_positions(client):
    today = date.today()
    for start, end, kind in (
        (today - timedelta(days=30), None, "job"),  # current
        (today - timedelta(days=90), today - timedelta(days=60), "job"),  # ended
        (today + timedelta(days=10), None, "job"),  # not started yet
        (today - timedelta(days=30), None, "education"),  # not a position
    ):
        entry = {
            "kind": kind,
            "date_start": start.isoformat(),
            "date_end": end and end.isoformat(),
            "employer": "Acme",
            "role": "Engineer",
            "tech": [],
        }
        assert client.post("/api/work-history", json=entry).status_code == 201
    assert client.get(URL).json()["employment"] == 1
