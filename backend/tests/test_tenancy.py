"""Tenants are kept apart: the API, ORM queries, settings rows, RQ jobs, the scheduler and, on
Postgres, row-level security (see ``app.tenancy``)."""

from datetime import date

import pytest
from fakeredis import FakeStrictRedis
from rq import Queue
from rq.exceptions import NoSuchJobError
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError

from app.api.routes import queue_status
from app.config import Settings, get_settings
from app.db import session_factory
from app.models import ApplicationStatus, FeedState, OpenRouterUsage, Tenant, User, WorkHistoryEntry
from app.queue import TenantJob, TenantQueue, fetch_tenant_job
from app.scheduler import scheduler
from app.services.applications import ensure_statuses
from app.services.companies import company_for
from app.services.cv_settings import get_cv_settings
from app.services.openrouter import Usage, record_usage
from app.tasks.cv.generate import Llm
from app.tenancy import current_tenant, tenant_context
from tests.conftest import sign_up, work_history_entry

ENTRY = {"date_start": "2021-03-01", "date_end": None, "employer": "Acme", "role": "Dev", "tech": []}


def whoami() -> str:
    """An RQ job: the tenant it runs as."""
    return current_tenant.get()


def test_tenants_see_only_their_own_data(managed, db_session):
    alice, bob = sign_up("alice"), sign_up("bob")
    created = alice.post("/api/work-history", json=ENTRY)
    assert created.status_code == 201, created.text
    entry_id = created.json()["id"]

    assert len(alice.get("/api/work-history").json()) == 1
    assert bob.get("/api/work-history").json() == []
    assert work_history_entry(bob, entry_id) is None
    assert bob.delete(f"/api/work-history/{entry_id}").status_code == 404
    assert work_history_entry(alice, entry_id) is not None

    # The same link is a different job in each tenant.
    job = {"title": "Dev", "company": "Acme", "link": "https://x.io/1"}
    assert alice.post("/api/jobs/manual", json=job).status_code == 201
    assert bob.post("/api/jobs/manual", json=job).status_code == 201
    assert bob.post("/api/jobs/manual", json=job).status_code == 409

    tenants = set(db_session.scalars(select(User.tenant_id)))
    assert len(tenants) == 2 and set(db_session.scalars(select(Tenant.id))) == tenants


def _add_entry(engine, name: str) -> int:
    with tenant_context(name), session_factory(engine)() as session:
        entry = WorkHistoryEntry(date_start=date(2020, 1, 1), employer="Acme", role="Dev", tech=[])
        session.add(entry)
        session.commit()
        return entry.id


def test_orm_queries_only_reach_the_current_tenant(engine):
    entry_id = _add_entry(engine, "a")
    with tenant_context("b"), session_factory(engine)() as session:
        assert session.get(WorkHistoryEntry, entry_id) is None
        assert session.scalar(select(func.count()).select_from(WorkHistoryEntry)) == 0
        assert session.execute(update(WorkHistoryEntry).values(role="Hacked")).rowcount == 0
        assert session.execute(delete(WorkHistoryEntry)).rowcount == 0
        session.commit()
    with tenant_context("a"), session_factory(engine)() as session:
        assert session.get(WorkHistoryEntry, entry_id).role == "Dev"


def test_natural_keys_and_settings_are_per_tenant(engine):
    settings_ids = {}
    for name in ("a", "b"):
        with tenant_context(name), session_factory(engine)() as session:
            assert company_for(session, "Acme Corp").tenant_id == name
            session.add(FeedState(stream=FeedState.ORIGIN, value=name))
            ensure_statuses(session)
            session.commit()
            settings_ids[name] = get_cv_settings(session).id
            assert get_cv_settings(session).id == settings_ids[name]
            assert session.scalar(select(FeedState.value)) == name
            assert session.scalar(select(func.count()).select_from(ApplicationStatus)) == len(ApplicationStatus.DEFAULTS)
    assert settings_ids["a"] != settings_ids["b"]


def test_jobs_run_as_the_tenant_that_enqueued_them():
    queue = TenantQueue("jobs", connection=FakeStrictRedis())
    with tenant_context("a"):
        job = queue.enqueue(whoami, meta={"tenant": "b", "kind": "x"})  # a caller cannot pick the tenant
    assert job.meta == {"tenant": "a", "kind": "x"}
    assert TenantJob.fetch(job.id, connection=queue.connection).perform() == "a"

    with pytest.raises(NoSuchJobError):
        fetch_tenant_job(job.id, queue)  # the default tenant
    with tenant_context("a"):
        assert fetch_tenant_job(job.id, queue).id == job.id


def test_queue_status_lists_only_the_tenants_jobs(managed, fake_queue, db_session):
    alice, bob = sign_up("alice"), sign_up("bob")
    with tenant_context(db_session.scalar(select(User.tenant_id).where(User.username == "alice"))):
        fake_queue.enqueue(whoami)
    assert alice.get("/api/queue").json()["pending_count"] == 1
    assert bob.get("/api/queue").json() == {"current": None, "pending": [], "pending_count": 0, "ahead": None}


def test_queue_status_pages_through_other_tenants_jobs(managed, fake_queue, db_session, monkeypatch):
    monkeypatch.setattr(queue_status, "CHUNK", 2)
    bob = sign_up("bob")
    bobs = db_session.scalar(select(User.tenant_id).where(User.username == "bob"))
    # Enqueued before tenants existed (no meta): the default tenant's.
    Queue("jobs", connection=fake_queue.connection).enqueue(whoami, job_id="old")
    for i in range(5):
        for name, prefix in (("a", "a"), (bobs, "b")):
            with tenant_context(name):
                fake_queue.enqueue(whoami, job_id=f"{prefix}{i}")

    body = bob.get("/api/queue?limit=2").json()
    assert [j["job_id"] for j in body["pending"]] == ["b0", "b1"]
    assert body["pending_count"] == 5
    assert queue_status._own_ids(fake_queue, fake_queue.get_job_ids(), "default") == ["old"]


def test_scheduler_ticks_every_registered_tenant(engine, monkeypatch):
    assert scheduler.list_tenants() == ["default"]  # self-hosted

    monkeypatch.setenv("MULTITENANT", "true")
    get_settings.cache_clear()
    with session_factory(engine)() as session:
        session.add_all([Tenant(id="a"), Tenant(id="b")])
        session.commit()
    queue = TenantQueue("jobs", connection=FakeStrictRedis())
    schedulers: dict[str, list] = {}

    scheduler.tick_all(queue, schedulers)

    assert set(schedulers) == {"a", "b"}
    ids = set(queue.job_ids)
    assert {f"{scheduler.EVALUATE_JOB_ID}__a", f"{scheduler.EVALUATE_JOB_ID}__b"} <= ids
    assert {f"{scheduler.FEED_SYNC_JOB_ID}__a", f"{scheduler.FEED_SYNC_JOB_ID}__b"} <= ids
    assert all(queue.fetch_job(i).meta["tenant"] == i.rsplit("__", 1)[1] for i in ids)


def test_cv_llm_threads_record_usage_for_the_tenant(engine):
    def call(service):
        record_usage(service.session, source="t", kind="chat", model="m", status="ok", usage=Usage(cost=0.5))

    with tenant_context("a"):
        Llm(Settings(cors_origins=[])).run_all([call, call])
    with tenant_context("a"), session_factory(engine)() as session:
        assert session.scalar(select(OpenRouterUsage.calls)) == 2


def test_row_level_security_isolates_raw_sql(engine):
    if engine.dialect.name != "postgresql":
        pytest.skip("row-level security is a Postgres feature")
    _add_entry(engine, "a")
    _add_entry(engine, "b")

    def count(tenant_id: str | None) -> int:
        with engine.begin() as conn:
            if tenant_id:
                conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_id})
            return conn.execute(text("SELECT count(*) FROM work_history")).scalar()

    assert count("a") == 1
    assert count(None) == 0  # no tenant: nothing
    with pytest.raises(DBAPIError, match="row-level security"), engine.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', 'b', true)"))
        conn.execute(
            text(
                "INSERT INTO work_history (tenant_id, kind, date_start, employer, role, tech, created_at, updated_at)"
                " VALUES ('a', 'job', '2020-01-01', 'X', 'Y', '[]', now(), now())"
            )
        )


def test_queue_status_tells_each_tenant_its_place_in_line(managed, fake_queue, db_session):
    alice, bob = sign_up("alice"), sign_up("bob")
    tenants = dict(db_session.execute(select(User.username, User.tenant_id)).all())
    for name, job_id in (("bob", "b0"), ("bob", "b1"), ("alice", "a0"), ("bob", "b2")):
        with tenant_context(tenants[name]):
            fake_queue.enqueue(whoami, job_id=job_id)

    assert alice.get("/api/queue").json()["ahead"] == 2
    assert bob.get("/api/queue").json()["ahead"] == 0
    assert sign_up("carol").get("/api/queue").json()["ahead"] is None
