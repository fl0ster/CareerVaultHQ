from datetime import UTC, date, datetime, timedelta

from tests.test_applications_api import BASE, seed_cv_inputs, seed_evaluation
from tests.test_jobs_api import seed_evaluated

URL = "/api/dashboard/stats"


def links(stats):
    return {(link["source"], link["target"]): link["value"] for link in stats["flow"]["links"]}


def inflow(stats):
    """``{node id: what flows into it}``, the root counting what flows out."""
    totals: dict[str, int] = {}
    for (source, target), value in links(stats).items():
        totals[target] = totals.get(target, 0) + value
        if source == "relevant":
            totals["relevant"] = totals.get("relevant", 0) + value
    return totals


def test_empty_database(client):
    stats = client.get(URL).json()
    assert stats["flow"] == {"nodes": [], "links": []}
    assert (stats["jobs_inbox"], stats["active"], stats["applied"], stats["responded"]) == (0, 0, 0, 0)
    assert len(stats["weekly_applied"]) == 8
    assert all(w["count"] == 0 for w in stats["weekly_applied"])
    assert stats["upcoming"] == []


def test_scored_jobs_use_the_newest_evaluation(client, db_session):
    seed_evaluated(db_session, 10)  # nine scored, three at or above the 0.6 threshold
    stats = client.get(URL).json()
    # Scored but not relevant jobs are left out of the flow.
    assert links(stats) == {("relevant", "relevant:waiting"): 3}
    assert stats["jobs_inbox"] == 3
    nodes = {n["id"]: (n["label"], n["column"], n["kind"]) for n in stats["flow"]["nodes"]}
    assert nodes == {
        "relevant": ("Relevant", 0, "stage"),
        "relevant:waiting": ("Not applied yet", 1, "pending"),
    }


def test_funnel_counts_stages_reached(client, db_session):
    seed_cv_inputs(client, db_session)

    def application(i, *states):
        app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, i).id}).json()["id"]
        for key in states:
            assert client.post(f"{BASE}/{app_id}/events", json={"status": key}).status_code == 201
        return app_id

    application(0)
    application(1, "APPLIED")
    application(2, "APPLIED", "REJECTED")
    application(3, "APPLIED", "INTERVIEW")
    offer = application(4, "APPLIED", "INTERVIEW", "OFFER")
    assert client.post(f"{BASE}/{offer}/accept", json={"start_date": "2027-01-01"}).status_code == 200

    stats = client.get(URL).json()
    assert links(stats) == {
        ("relevant", "applied"): 4,
        ("relevant", "relevant:waiting"): 1,
        ("applied", "round:1"): 2,
        ("applied", "applied:waiting"): 1,
        ("applied", "rejected"): 1,
        ("round:1", "round:1:waiting"): 1,
        ("round:1", "offer"): 1,
        ("offer", "offer:accepted"): 1,
    }
    # Every node passes on what reaches it.
    totals = inflow(stats)
    for node in ("relevant", "applied", "round:1"):
        assert sum(v for (s, _), v in links(stats).items() if s == node) == totals[node]
    # Shortlisted, applied and interviewing are still open.
    assert (stats["active"], stats["interviews"], stats["offers"]) == (3, 1, 0)
    assert (stats["applied"], stats["responded"]) == (4, 3)
    assert stats["weekly_applied"][-1]["count"] == 4


def test_upcoming_lists_scheduled_rounds(client, db_session):
    seed_cv_inputs(client, db_session)
    app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, 0).id}).json()["id"]
    client.post(f"{BASE}/{app_id}/events", json={"status": "APPLIED"})
    client.post(f"{BASE}/{app_id}/events", json={"status": "INTERVIEW"})  # enters the stage
    client.post(f"{BASE}/{app_id}/events", json={"status": "INTERVIEW"})  # round 1 held
    client.patch(f"{BASE}/{app_id}", json={"interview_rounds": 3})  # rounds 2 and 3 planned
    planned = client.get(f"{BASE}/{app_id}").json()["planned_events"]
    soon = datetime.now(UTC) + timedelta(days=2)
    client.patch(
        f"{BASE}/{app_id}/events/{planned[1]['id']}",
        json={"occurred_at": soon.isoformat(), "title": "Technical"},
    )

    upcoming = client.get(URL).json()["upcoming"]
    assert len(upcoming) == 1  # the unscheduled round is left out
    assert upcoming[0] | {"scheduled_at": None} == {
        "application_id": app_id,
        "job_title": "Title 0",
        "company": "Acme 0",
        "title": "Technical",
        "round": 3,
        "scheduled_at": None,
    }


def test_flow_splits_every_way_an_application_can_stop(client, db_session):
    seed_cv_inputs(client, db_session)

    def application(i, *states):
        app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, i).id}).json()["id"]
        for key in states:
            assert client.post(f"{BASE}/{app_id}/events", json={"status": key}).status_code == 201
        return app_id

    application(0, "CLOSED")
    application(1, "APPLIED", "CLOSED")
    application(2, "APPLIED", "INTERVIEW", "REJECTED")
    application(3, "APPLIED", "INTERVIEW", "CLOSED")
    declined = application(4, "APPLIED", "INTERVIEW", "OFFER")
    assert client.post(f"{BASE}/{declined}/decline", json={"note": "no"}).status_code == 200

    stats = client.get(URL).json()
    assert links(stats) == {
        ("relevant", "applied"): 4,
        ("relevant", "relevant:drop"): 1,
        ("applied", "round:1"): 3,
        ("applied", "closed"): 1,
        ("round:1", "rejected"): 1,
        ("round:1", "closed"): 1,
        ("round:1", "offer"): 1,
        ("offer", "offer:declined"): 1,
    }
    assert (stats["applied"], stats["responded"], stats["active"]) == (4, 3, 0)


def test_flow_splits_interviews_by_rounds_held(client, db_session):
    seed_cv_inputs(client, db_session)

    def application(i, rounds, *after):
        app_id = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, i).id}).json()["id"]
        # The first INTERVIEW enters the stage; each one after it is a held round.
        for key in ("APPLIED", "INTERVIEW", *["INTERVIEW"] * rounds, *after):
            assert client.post(f"{BASE}/{app_id}/events", json={"status": key}).status_code == 201

    application(0, 1, "REJECTED")
    application(1, 2, "REJECTED")
    application(2, 3, "OFFER")
    application(3, 3)
    application(4, 1, "OFFER")

    stats = client.get(URL).json()
    assert links(stats) == {
        ("relevant", "applied"): 5,
        ("applied", "round:1"): 5,
        ("round:1", "round:2"): 3,
        ("round:1", "offer"): 1,
        ("round:1", "rejected"): 1,
        ("round:2", "round:3"): 2,
        # Rejections after any round meet in one node in the last column.
        ("round:2", "rejected"): 1,
        ("round:3", "offer"): 1,
        ("round:3", "round:3:waiting"): 1,
        # Offers from every round meet in one node after the last round.
        ("offer", "offer:offer"): 2,
    }
    columns = {n["id"]: n["column"] for n in stats["flow"]["nodes"]}
    assert (columns["round:1"], columns["round:3"], columns["offer"], columns["offer:offer"], columns["rejected"]) == (
        2,
        4,
        5,
        6,
        6,
    )
    labels = {n["id"]: n["label"] for n in stats["flow"]["nodes"]}
    assert (labels["round:2"], labels["offer"], labels["offer:offer"]) == ("2nd Round", "Offer", "Deciding")


def test_round_labels_are_ordinals():
    from app.services.dashboard import _round_label

    assert [_round_label(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == [
        "1st Round",
        "2nd Round",
        "3rd Round",
        "4th Round",
        "11th Round",
        "12th Round",
        "13th Round",
        "21st Round",
        "22nd Round",
    ]


def test_weekly_applied_buckets_by_first_applied_date(client, db_session):
    seed_cv_inputs(client, db_session)
    now = datetime.now(UTC)
    for i, days_ago in enumerate((0, 7, 7, 14, 70)):  # the last one is outside the 8 weeks
        app = client.post(BASE, json={"job_evaluation_id": seed_evaluation(db_session, i).id}).json()
        app_id = app["id"]
        # Applying cannot be dated before shortlisting, so shortlist well before.
        shortlisted = {"occurred_at": (now - timedelta(days=100)).isoformat()}
        assert client.patch(f"{BASE}/{app_id}/events/{app['events'][0]['id']}", json=shortlisted).status_code == 200
        when = (now - timedelta(days=days_ago)).isoformat()
        assert client.post(f"{BASE}/{app_id}/events", json={"status": "APPLIED", "occurred_at": when}).status_code == 201

    weeks = client.get(URL).json()["weekly_applied"]
    assert [w["count"] for w in weeks] == [0, 0, 0, 0, 0, 1, 2, 1]
    starts = [date.fromisoformat(w["week_start"]) for w in weeks]
    assert all(s.weekday() == 0 for s in starts)
    assert starts[-1] == now.date() - timedelta(days=now.weekday())
