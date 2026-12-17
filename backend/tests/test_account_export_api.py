"""The whole-account archive: ``GET /api/account/export`` and ``POST /api/account/import``."""

from __future__ import annotations

import io
import json
import os
import tracemalloc
import zipfile
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.db import Base, session_factory
from app.main import app
from app.models import (
    Application,
    ApplicationEvent,
    ApplicationStatus,
    CandidateDetails,
    CandidateProfile,
    Company,
    CVSettings,
    GeneratedCV,
    GmailMonitorSettings,
    GmailProcessedMail,
    Job,
    JobDecision,
    JobParseResult,
    OpenRouterUsage,
    User,
    WorkHistoryEntry,
    WorkJournalEntry,
    WorkJournalMonth,
)
from app.services import account_export
from app.services.applications import ensure_statuses
from app.tasks.cv.generate import cv_dir
from app.tenancy import TenantMixin, tenant_context
from tests.conftest import add_company, ensure_source, sign_up


def _settings():
    return app.dependency_overrides[get_settings]()


def _seed(session, settings) -> dict:
    """One of everything, in the current tenant; returns the ids the tests look at."""
    ensure_statuses(session)
    statuses = {s.key: s for s in session.scalars(select(ApplicationStatus))}
    acme = add_company(session, "Acme Corp")
    acme.tag, acme.notes = "favourite", "Great people"
    shady = add_company(session, "Shady Ltd")
    shady.filtered_out = True
    add_company(session, "Plain Co")  # nothing personal: not exported

    older = WorkHistoryEntry(
        employer="Old Co", role="Dev", date_start=date(2018, 1, 1), date_end=date(2020, 1, 1), tech=["Go"]
    )
    current = WorkHistoryEntry(employer="Acme Corp", role="Lead", date_start=date(2020, 2, 1), tech=["Python"])
    session.add_all([older, current])
    session.flush()
    session.add_all(
        [
            WorkJournalEntry(work_history_id=current.id, logged_on=date(2024, 5, 2), body="Shipped the export"),
            WorkJournalMonth(work_history_id=current.id, month=date(2024, 5, 1), summary="May", source_hash="h"),
            CandidateDetails(first_name="Ada", last_name="L", email="ada@example.com", photo="data:image/png;base64,AA=="),
            CVSettings(consent_text="I consent", theme="classic"),
            CandidateProfile(content="Strong engineer", work_history_id="wh-hash"),
            GmailMonitorSettings(enabled=True, script_url="https://script.example/exec", secret="top-secret"),
            OpenRouterUsage(
                hour=datetime(2024, 5, 1, 10, tzinfo=UTC),
                source="t",
                kind="chat",
                model="m",
                status="ok",
                calls=1,
                total_tokens=500,
            ),
        ]
    )

    job = Job(link="https://jobs.example/1", source=ensure_source(session))
    session.add(job)
    session.flush()
    parsed = JobParseResult(
        job_id=job.id, title="Staff Engineer", company_id=acme.id, description="Build things", work_mode="remote"
    )
    session.add(parsed)
    session.flush()
    pipeline = {"main": [{"id": current.id, "role": "Lead"}], "early": [{"id": older.id}], "relevance": [{"id": older.id}]}
    cv = GeneratedCV(job_parse_result_id=parsed.id, status="finished", pipeline=pipeline, headline_role="Lead")
    session.add(cv)
    session.flush()
    folder = cv_dir(settings, cv.id)
    folder.mkdir(parents=True)
    (folder / "cv.pdf").write_bytes(b"%PDF-1.4 fake")
    (folder / "cv.tex").write_text("\\documentclass{article}")
    cv.pdf_path, cv.tex_path = str(folder / "cv.pdf"), str(folder / "cv.tex")
    application = Application(
        job_parse_result_id=parsed.id,
        generated_cv_id=cv.id,
        notes="Call back Monday",
        cv_overrides={"roles": {str(older.id): "drop"}, "contexts": {str(current.id): "Led the team"}},
    )
    session.add(application)
    session.flush()
    session.add_all(
        [
            ApplicationEvent(application_id=application.id, status_id=statuses["APPLIED"].id, note="sent"),
            ApplicationEvent(application_id=application.id, status_id=statuses["OFFER"].id),
            GmailProcessedMail(message_id="m1", outcome="applied", application_id=application.id),
        ]
    )
    current.application_id = application.id
    session.commit()
    return {
        "older": older.id,
        "current": current.id,
        "application": application.id,
        "cv": cv.id,
        "parsed": parsed.id,
        "acme": acme.id,
        "shady": shady.id,
        "plain": add_company(session, "Plain Co").id,
    }


def _export(client) -> bytes:
    res = client.get("/api/account/export")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/zip"
    assert "pica-export-" in res.headers["content-disposition"]
    return res.content


def _members(blob: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _data(blob: bytes, table: str) -> list[dict]:
    return json.loads(_members(blob)[f"data/{table}.json"])


def _upload(client, blob: bytes, path: str = "/api/account/import"):
    return client.post(path, files={"file": ("export.zip", blob, "application/zip")})


def _count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_every_tenant_table_is_exported_or_excluded():
    tenant_tables = {m.class_.__tablename__ for m in Base.registry.mappers if issubclass(m.class_, TenantMixin)}
    exported = {m.__tablename__ for m in account_export.EXPORTED}
    assert not exported & account_export.EXCLUDED
    assert tenant_tables == exported | account_export.EXCLUDED, "decide whether a new table is exported"


def test_export_holds_the_users_data_and_no_secrets(client, db_session):
    ids = _seed(db_session, _settings())
    blob = _export(client)
    members = _members(blob)

    manifest = json.loads(members["manifest.json"])
    assert manifest["format"] == account_export.FORMAT
    assert manifest["alembic_revision"]
    assert manifest["counts"]["work_history"] == 2
    assert manifest["omitted"] == {"gmail_monitor_settings": ["secret"]}
    assert "README.txt" in members

    companies = {c["id"]: c for c in _data(blob, "companies")}
    assert companies[ids["acme"]]["tag"] == "favourite" and companies[ids["acme"]]["notes"] == "Great people"
    assert companies[ids["shady"]]["filtered_out"] is True
    assert ids["plain"] not in companies

    jobs = json.loads(members["data/jobs.json"])
    assert [(j["id"], j["title"], j["company"]) for j in jobs] == [(ids["parsed"], "Staff Engineer", "Acme Corp")]
    assert _data(blob, "applications")[0]["job_parse_result_id"] == ids["parsed"]

    cv = _data(blob, "generated_cvs")[0]
    assert cv["pdf_path"] == f"files/cv/{ids['cv']}/cv.pdf" and cv["tex_path"] is None
    assert members[cv["pdf_path"]] == b"%PDF-1.4 fake"
    assert [name for name in members if name.startswith("files/")] == [cv["pdf_path"]]  # no TeX or leftovers

    assert _data(blob, "work_journal_entries")[0]["body"] == "Shipped the export"
    assert _data(blob, "openrouter_usage")[0]["total_tokens"] == 500
    assert all("tenant_id" not in row for row in _data(blob, "work_history"))
    gmail = _data(blob, "gmail_monitor_settings")[0]
    assert "secret" not in gmail and gmail["script_url"] == "https://script.example/exec"
    assert b"top-secret" not in blob
    for excluded in ("job_parse_results", "job_evaluations", "job_decisions", "scrape_runs"):
        assert f"data/{excluded}.json" not in members


def test_export_never_holds_another_tenants_rows(client, db_session, engine):
    _seed(db_session, _settings())
    with tenant_context("other"), session_factory(engine)() as other:
        other.add(WorkHistoryEntry(employer="Secret Employer", role="Spy", date_start=date(2019, 1, 1), tech=[]))
        add_company(other, "Their Co").notes = "theirs"
        other.commit()
    blob = _export(client)
    assert b"Secret Employer" not in blob and b"Their Co" not in blob


def test_restore_on_a_fresh_install_rebuilds_everything(client, db_session, engine):
    settings = _settings()
    ids = _seed(db_session, settings)
    blob = _export(client)

    with tenant_context("fresh"), session_factory(engine)() as session:
        archive = account_export.read_archive(io.BytesIO(blob))
        account_export.restore(session, settings, archive)

        entries = {e.role: e for e in session.scalars(select(WorkHistoryEntry))}
        assert set(entries) == {"Dev", "Lead"}
        lead, dev = entries["Lead"], entries["Dev"]
        assert lead.tenant_id == "fresh"
        assert [n.body for n in lead.journal_entries] == ["Shipped the export"]
        assert [m.summary for m in lead.journal_months] == ["May"]

        application = session.scalar(select(Application))
        assert application.notes == "Call back Monday"
        assert lead.application_id == application.id
        assert application.cv_overrides == {"roles": {str(dev.id): "drop"}, "contexts": {str(lead.id): "Led the team"}}
        assert [e.status.key for e in application.history] == ["APPLIED", "OFFER"]

        parsed = application.job_parse_result
        assert (parsed.title, parsed.company_id, parsed.work_mode) == ("Staff Engineer", ids["acme"], "remote")
        assert parsed.job.link == "https://jobs.example/1" and parsed.job.source.key == "manual"
        assert session.scalar(select(JobDecision.decision)) == JobDecision.ACCEPTED

        cv = application.generated_cv
        assert cv.pipeline["main"][0]["id"] == lead.id and cv.pipeline["early"][0]["id"] == dev.id
        assert cv.pipeline["relevance"][0]["id"] == dev.id
        assert open(cv.pdf_path, "rb").read() == b"%PDF-1.4 fake"
        assert cv.pdf_path.startswith(str(cv_dir(settings, cv.id)))

        acme = session.get(Company, ("fresh", ids["acme"]))
        assert (acme.tag, acme.notes) == ("favourite", "Great people")
        assert session.get(Company, ("fresh", ids["shady"])).filtered_out is True
        assert session.scalar(select(CandidateDetails.photo)) == "data:image/png;base64,AA=="
        assert session.scalar(select(CVSettings.consent_text)) == "I consent"
        assert session.scalar(select(CandidateProfile.content)) == "Strong engineer"
        mail = session.scalar(select(GmailProcessedMail))
        assert mail.application_id == application.id
        gmail = session.scalar(select(GmailMonitorSettings))
        assert gmail.secret and gmail.secret != "top-secret" and gmail.enabled is False
        assert _count(session, OpenRouterUsage) == 0  # usage is never restored

    # The source tenant is untouched.
    db_session.expire_all()
    assert _count(db_session, WorkHistoryEntry) == 2
    assert open(db_session.get(GeneratedCV, ids["cv"]).pdf_path, "rb").read() == b"%PDF-1.4 fake"


def test_restore_replaces_the_current_data_and_reuses_known_jobs(client, db_session):
    settings = _settings()
    ids = _seed(db_session, settings)
    blob = _export(client)
    old_cv_folder = cv_dir(settings, ids["cv"])

    # Changes made after the export are undone by the restore.
    db_session.add(WorkHistoryEntry(employer="New Co", role="Later", date_start=date(2023, 1, 1), tech=[]))
    db_session.get(Company, ("default", ids["plain"])).tag = "avoid"
    db_session.commit()

    res = _upload(client, blob)
    assert res.status_code == 200, res.text
    assert res.json()["restored"]["work_history"] == 2
    assert "openrouter_usage" not in res.json()["restored"]

    db_session.expire_all()
    assert sorted(db_session.scalars(select(WorkHistoryEntry.role))) == ["Dev", "Lead"]
    assert db_session.get(Company, ("default", ids["plain"])).tag is None
    application = db_session.scalar(select(Application))
    assert application.job_parse_result_id == ids["parsed"]  # the feed job is still here
    assert _count(db_session, Job) == 1 and _count(db_session, JobParseResult) == 1
    assert _count(db_session, Application) == 1 and _count(db_session, ApplicationEvent) == 2
    assert _count(db_session, OpenRouterUsage) == 1  # the token allowance keeps counting it
    assert db_session.scalar(select(GmailMonitorSettings.secret)) == "top-secret"
    assert db_session.scalar(select(GmailMonitorSettings.enabled)) is True
    assert _count(db_session, CandidateProfile) == 1  # same work history: no second profile
    cv = application.generated_cv
    assert open(cv.pdf_path, "rb").read() == b"%PDF-1.4 fake"
    if cv.id != ids["cv"]:
        assert not old_cv_folder.exists()

    # Restoring twice gives the same result.
    assert _upload(client, blob).status_code == 200
    db_session.expire_all()
    assert _count(db_session, WorkHistoryEntry) == 2 and _count(db_session, Application) == 1


def test_preview_compares_and_writes_nothing(client, db_session):
    _seed(db_session, _settings())
    blob = _export(client)
    db_session.add(WorkHistoryEntry(employer="New Co", role="Later", date_start=date(2023, 1, 1), tech=[]))
    db_session.commit()

    res = _upload(client, blob, "/api/account/import/preview")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["incoming"]["work_history"] == 2 and body["current"]["work_history"] == 3
    assert body["incoming"]["applications"] == 1 and body["exported_at"]
    db_session.expire_all()
    assert _count(db_session, WorkHistoryEntry) == 3


def _rezip(blob: bytes, change) -> bytes:
    members = _members(blob)
    change(members)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return out.getvalue()


def _manifest(**changes):
    def change(members):
        members["manifest.json"] = json.dumps(json.loads(members["manifest.json"]) | changes).encode()

    return change


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_manifest(format_version=account_export.FORMAT_VERSION + 1), "newer version"),
        (_manifest(alembic_revision="9999_from_the_future"), "newer version"),
        (_manifest(format="something-else"), "does not describe"),
        (lambda m: m.__setitem__("../evil.txt", b"x"), "unsafe path"),
        (lambda m: m.__setitem__("files/cv/1/../../evil", b"x"), "unsafe path"),
        (lambda m: m.__setitem__("data/users.json", b"[]"), "unknown data file"),
        (lambda m: m.__setitem__("data/work_history.json", b"{not json"), "not valid JSON"),
        (lambda m: m.__setitem__("data/jobs.json", b"[]"), "not in the archive"),
        (lambda m: m.pop("manifest.json"), "no manifest.json"),
        (lambda m: m.__setitem__("files/cv/1/cv.tex", b"x"), "unexpected file"),
        (lambda m: m.__setitem__("files/cv/1/other.pdf", b"x"), "more than one PDF"),
    ],
)
def test_a_bad_archive_is_refused_and_nothing_changes(client, db_session, change, message):
    _seed(db_session, _settings())
    blob = _rezip(_export(client), change)
    db_session.add(WorkHistoryEntry(employer="New Co", role="Later", date_start=date(2023, 1, 1), tech=[]))
    db_session.commit()

    for path in ("/api/account/import/preview", "/api/account/import"):
        res = _upload(client, blob, path)
        assert res.status_code == 422, res.text
        assert message in res.json()["detail"]
    db_session.expire_all()
    assert _count(db_session, WorkHistoryEntry) == 3
    assert _count(db_session, Application) == 1


def test_a_bad_value_is_refused(client, db_session):
    _seed(db_session, _settings())

    def change(members):
        rows = json.loads(members["data/work_history.json"])
        rows[0]["date_start"] = "yesterday"
        members["data/work_history.json"] = json.dumps(rows).encode()

    res = _upload(client, _rezip(_export(client), change))
    assert res.status_code == 422 and "bad date_start" in res.json()["detail"]


def test_not_a_zip_or_empty(client):
    assert _upload(client, b"hello").status_code == 422
    assert _upload(client, b"").status_code == 400


def test_an_empty_account_round_trips(client, db_session):
    blob = _export(client)
    res = _upload(client, blob)
    assert res.status_code == 200, res.text
    assert set(res.json()["restored"].values()) == {0}


def test_a_tampered_account_file_grants_nothing(managed, db_session):
    """``account.json`` is for reading only: editing it never makes the account an admin or
    gives it tokens, and the users table cannot be smuggled in as a data file."""
    alice = sign_up("alice", tokens=100)
    alice.post("/api/work-history", json={"employer": "Acme", "role": "Dev", "date_start": "2020-01-01", "tech": []})
    blob = alice.get("/api/account/export").content
    account = json.loads(_members(blob)["account.json"])
    assert account["is_admin"] is False and account["llm_tokens_granted"] == 100

    def promote(members):
        tampered = account | {"is_admin": True, "llm_tokens_granted": 10**9, "username": "root"}
        members["account.json"] = json.dumps(tampered).encode()

    res = alice.post("/api/account/import", files={"file": ("export.zip", _rezip(blob, promote), "application/zip")})
    assert res.status_code == 200, res.text
    user = db_session.scalar(select(User).where(User.username == "alice"))
    assert (user.is_admin, user.llm_tokens_granted) == (False, 100)
    assert db_session.scalar(select(User).where(User.username == "root")) is None
    assert alice.get("/api/admin/users").status_code == 403

    def smuggle(members):
        members["data/users.json"] = json.dumps([{"id": user.id, "username": "alice", "is_admin": True}]).encode()

    res = alice.post("/api/account/import", files={"file": ("export.zip", _rezip(blob, smuggle), "application/zip")})
    assert res.status_code == 422 and "unknown data file" in res.json()["detail"]
    db_session.expire_all()
    assert db_session.get(User, user.id).is_admin is False


def test_a_large_cv_is_streamed_not_held_in_memory(client, db_session):
    """A CV PDF goes from the upload to disk in chunks: restoring a 64 MB one keeps the
    Python heap far below its size (a Raspberry Pi has 1 GB in all)."""
    settings = _settings()
    ids = _seed(db_session, settings)
    big = b"%PDF-1.4\n" + bytes(64 * 1024 * 1024)
    (cv_dir(settings, ids["cv"]) / "cv.pdf").write_bytes(big)
    blob = _export(client)

    tracemalloc.start()
    try:
        archive = account_export.read_archive(io.BytesIO(blob))
        account_export.restore(db_session, settings, archive)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 16 * 1024 * 1024, f"peak {peak} bytes"
    db_session.expire_all()
    restored = db_session.scalar(select(GeneratedCV))
    assert os.path.getsize(restored.pdf_path) == len(big)


def test_data_files_over_the_memory_cap_are_refused(client, db_session, monkeypatch):
    _seed(db_session, _settings())
    blob = _export(client)
    monkeypatch.setattr(account_export, "MAX_DATA_BYTES", 1024)
    res = _upload(client, blob)
    assert res.status_code == 422 and "data files are too large" in res.json()["detail"]
