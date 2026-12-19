"""Export everything stored for the current tenant as one ZIP archive, and restore it.

The archive is the user's copy of their data (GDPR right of access and portability), in
plain JSON a person can read:

* ``manifest.json``: ``FORMAT`` / ``FORMAT_VERSION``, the Alembic revision of the database
  it came from, when and by which app version, and the row count of each file.
* ``account.json``: the account (user name, dates, LLM allowance). Never restored.
* ``data/<table>.json``: the rows of each table in ``EXPORTED``, every column but
  ``tenant_id`` (and the ``OMITTED`` secrets), in id order.
* ``data/jobs.json``: the jobs the user applied to or generated a CV for (``JOB_SNAPSHOT``),
  which ``applications`` and ``generated_cvs`` point at by their ``job_parse_result_id``.
  The job feed itself (``EXCLUDED``) is not exported: it is scraped and scored again.
* ``files/cv/<generated_cv id>/<name>.pdf``: the PDF of each generated CV (its other files,
  TeX source and build leftovers, are not needed: the rest of the CV is in its row).
* ``README.txt``.

Restoring (``restore``) *replaces* the user's data with the archive's: what the archive
holds is deleted first, then inserted with new ids, every reference remapped (also the
work-history ids inside CV pipelines and edits). The whole archive is checked before
anything is written, and the restore is one transaction. A few tables are merged instead
of replaced, so that nothing outside the archive breaks: see ``restore``.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import uuid
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import IO, Any

from alembic.script import ScriptDirectory
from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import alembic_config
from app.models import (
    Application,
    ApplicationEvent,
    ApplicationStatus,
    CandidateDetails,
    CandidateProfile,
    Company,
    CVSettings,
    GeneratedCV,
    GmailInterviewMail,
    GmailMonitorSettings,
    GmailProcessedMail,
    Job,
    JobCategorySettings,
    JobDecision,
    JobParseResult,
    OpenRouterUsage,
    ScrapeSource,
    SupportPrompt,
    User,
    WorkHistoryEntry,
    WorkJournalEntry,
    WorkJournalMonth,
)
from app.services.career import split_location
from app.services.companies import company_for
from app.services.countries import split_country
from app.services.gmail_monitor import new_secret
from app.services.llm_access import tokens_used
from app.services.sources import manual_source
from app.tasks.cv.generate import cv_dir
from app.tasks.interview_prep import remap_note_links
from app.tasks.parse import manual
from app.tenancy import current_tenant

FORMAT = "pica-account-export"
FORMAT_VERSION = 1
"""Raised whenever the archive layout changes; a newer one is refused by ``read_archive``."""

EXPORTED: tuple[type, ...] = (
    WorkHistoryEntry,
    WorkJournalEntry,
    WorkJournalMonth,
    CandidateDetails,
    CandidateProfile,
    CVSettings,
    JobCategorySettings,
    Company,
    ScrapeSource,
    ApplicationStatus,
    GeneratedCV,
    Application,
    ApplicationEvent,
    GmailMonitorSettings,
    GmailProcessedMail,
    GmailInterviewMail,
    SupportPrompt,
    OpenRouterUsage,
)
"""Tenant tables written to ``data/<table>.json``."""

EXCLUDED: frozenset[str] = frozenset(
    {
        "feed_state",
        "scrape_runs",
        "jobs",
        "pending_job_parse_runs",
        "job_parse_results",
        "job_evaluations",
        "job_decisions",
        "job_evaluation_failures",
    }
)
"""Tenant tables left out: the job feed, its scores and the sync state (all rebuilt by the
feed). The jobs the user acted on travel as ``data/jobs.json`` instead. A new tenant table
must be added to ``EXPORTED`` or here (a test checks)."""

EXPORT_ONLY: frozenset[str] = frozenset({OpenRouterUsage.__tablename__})
"""Exported but never restored: the LLM usage is what the token allowance counts."""

OMITTED: dict[str, frozenset[str]] = {
    GmailMonitorSettings.__tablename__: frozenset({"secret"}),
}
"""Secrets never written to the archive. A restore keeps the current ones."""

JOBS_FILE = "data/jobs.json"
JOB_SNAPSHOT = (
    "link",
    "source",
    "title",
    "company_id",
    "company",
    "description",
    "salary",
    "work_mode",
    "interview_steps",
    "technologies",
)
"""Keys of a ``data/jobs.json`` entry, besides ``id`` (the ``job_parse_result_id``)."""

MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024
"""Unpacked size of the whole archive. CV PDFs never pass through memory (they are streamed
from the ZIP to disk one at a time), so this bounds disk use, not RAM."""
MAX_DATA_BYTES = 32 * 1024 * 1024
"""Unpacked size of all the JSON files together, which are loaded into memory: far above a
real account (mostly text), low enough for a small board (a Raspberry Pi has 1 GB)."""
MAX_MEMBERS = 10_000
COPY_CHUNK = 1024 * 1024

_CV_FILE = re.compile(r"^files/cv/(\d+)/([A-Za-z0-9_-][A-Za-z0-9._-]*\.pdf)$")
_DATA_FILE = re.compile(r"^data/([a-z_]+)\.json$")

README = """\
Pica data export
================

Everything Pica stores for your account, as plain JSON files.

manifest.json        what this archive is: format, export time, app version, row counts
account.json         your account (user name, sign-up date, LLM allowance)
data/<table>.json    one file per kind of data, one object per row, in id order:
  work_history            positions, education and certificates ("My Career")
  work_journal_entries    your work journal notes
  work_journal_months     the monthly summaries written from them
  candidate_details       personal details printed on CVs (name, contacts, photo)
  candidate_profiles      the candidate profile written from your work history
  cv_settings             CV settings (consent clause, theme, timeline rules)
  job_category_settings   the job categories you follow
  companies               companies you tagged, filtered out or wrote notes on,
                          and those of the jobs below
  scrape_sources          the job sources and whether you follow each
  application_statuses    the states an application can be in
  applications            your job applications
  application_events      what happened in each (applied, interviews and their prep
                          sheets, offer, ...)
  generated_cvs           the CVs generated for jobs
  gmail_*                 the Gmail monitor's settings and the mails it looked at
  openrouter_usage        LLM usage per hour (no prompts or answers are stored)
  support_prompt          when the support prompt was first shown
data/jobs.json       the jobs you applied to or generated a CV for
                     (applications and CVs point at them by job_parse_result_id)
files/cv/<id>/       the PDF of the generated CV with that id

To restore, open Import / Export in Pica and choose "Restore…".
A restore replaces the data in the account with the data in this archive.
"""


class ArchiveError(ValueError):
    """The uploaded file is not an archive ``restore`` can use; nothing was written."""


# --------------------------------------------------------------------------- export


def _tenant() -> str:
    return current_tenant.get()


def _columns(model: type) -> list[Any]:
    omitted = OMITTED.get(model.__tablename__, frozenset())
    return [c for c in model.__table__.columns if c.name != "tenant_id" and c.name not in omitted]


def _json_value(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def _rows(session: Session, model: type, *where: Any) -> list[dict]:
    """The current tenant's rows of ``model`` as JSON-ready dicts, in key order."""
    columns = _columns(model)
    order = [c for c in model.__table__.primary_key.columns if c.name != "tenant_id"]
    query = select(*columns).where(model.tenant_id == _tenant(), *where).order_by(*order)
    return [{c.name: _json_value(v) for c, v in zip(columns, row, strict=True)} for row in session.execute(query)]


def _exported_companies(session: Session, company_ids: set[str]) -> list[dict]:
    """Companies the user tagged, filtered out or wrote notes on, plus ``company_ids``."""
    personal = or_(Company.notes != "", Company.tag.is_not(None), Company.filtered_out.is_(True))
    return _rows(session, Company, or_(personal, Company.id.in_(company_ids)) if company_ids else personal)


def _job_snapshots(session: Session) -> list[dict]:
    """``data/jobs.json``: the parsed jobs that applications and generated CVs point at."""
    ids = set(session.scalars(select(Application.job_parse_result_id))) | set(
        session.scalars(select(GeneratedCV.job_parse_result_id))
    )
    if not ids:
        return []
    query = (
        select(JobParseResult, Job.link, ScrapeSource.key, Company.name)
        .join(Job, Job.id == JobParseResult.job_id)
        .join(ScrapeSource, ScrapeSource.id == Job.source_id)
        .outerjoin(Company, (Company.tenant_id == JobParseResult.tenant_id) & (Company.id == JobParseResult.company_id))
        .where(JobParseResult.id.in_(ids))
        .order_by(JobParseResult.id)
    )
    return [
        {
            "id": parsed.id,
            "link": link,
            "source": source,
            "title": parsed.title,
            "company_id": parsed.company_id,
            "company": company,
            "description": parsed.description,
            "salary": parsed.salary,
            "work_mode": parsed.work_mode,
            "interview_steps": parsed.interview_steps,
            "technologies": parsed.technologies,
        }
        for parsed, link, source, company in session.execute(query)
    ]


def _account(session: Session) -> dict:
    user = session.scalar(select(User).where(User.tenant_id == _tenant()))
    account: dict[str, Any] = {"tenant": _tenant(), "llm_tokens_used": tokens_used(session)}
    if user is not None:
        account |= {
            "username": user.username,
            "created_at": _json_value(user.created_at),
            "onboarded_at": _json_value(user.onboarded_at),
            "llm_allowance_enabled": user.llm_allowance_enabled,
            "llm_allowance_usd": user.llm_allowance_usd,
        }
    return account


def _cv_pdf(settings: Settings, cv_id: int, pdf_path: str | None) -> Path | None:
    """The CV's PDF when it is a regular file in the CV's own folder."""
    if not pdf_path:
        return None
    path = Path(pdf_path)
    if path.is_symlink() or not path.is_file() or path.resolve().parent != cv_dir(settings, cv_id):
        return None
    return path if _CV_FILE.match(_cv_member(cv_id, path.name)) else None


def _cv_member(cv_id: int, name: str) -> str:
    return f"files/cv/{cv_id}/{name}"


def alembic_revision(session: Session) -> str | None:
    """The database's revision of the app's own migrations (a deployment may add a branch of
    its own, see ``app.db.add_version_location``)."""
    ours = {s.revision for s in ScriptDirectory.from_config(alembic_config(extra=False)).walk_revisions()}
    heads = tuple(session.execute(text("SELECT version_num FROM alembic_version")).scalars())
    if not heads:
        return None
    # A head of the other branch stands for the revision of ours it depends on.
    below = ScriptDirectory.from_config(alembic_config()).iterate_revisions(heads, "base")
    return next((script.revision for script in below if script.revision in ours), None)


def write_archive(session: Session, settings: Settings, out: IO[bytes], now: datetime | None = None) -> dict:
    """Write the current tenant's archive to ``out``; returns its manifest."""
    now = now or datetime.now(UTC)
    jobs = _job_snapshots(session)
    data: dict[str, list[dict]] = {}
    for model in EXPORTED:
        if model is Company:
            data[model.__tablename__] = _exported_companies(session, {j["company_id"] for j in jobs if j["company_id"]})
        else:
            data[model.__tablename__] = _rows(session, model)
    cvs = data[GeneratedCV.__tablename__]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for cv in cvs:
            pdf = _cv_pdf(settings, cv["id"], cv.get("pdf_path"))
            cv["tex_path"] = None
            cv["pdf_path"] = _cv_member(cv["id"], pdf.name) if pdf else None
            if pdf:
                archive.write(pdf, cv["pdf_path"])
        for table, rows in data.items():
            archive.writestr(f"data/{table}.json", _dump(rows))
        archive.writestr(JOBS_FILE, _dump(jobs))
        archive.writestr("account.json", _dump(_account(session)))
        archive.writestr("README.txt", README)
        manifest = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "alembic_revision": alembic_revision(session),
            "app_version": settings.app_version,
            "exported_at": now.isoformat(),
            "omitted": {table: sorted(columns) for table, columns in OMITTED.items()},
            "counts": {table: len(rows) for table, rows in data.items()} | {"jobs": len(jobs)},
        }
        archive.writestr("manifest.json", _dump(manifest))
    return manifest


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def current_counts(session: Session) -> dict[str, int]:
    """Row counts of the tenant's data a restore would replace, keyed like the manifest's."""
    counts = {}
    for model in EXPORTED:
        if model.__tablename__ in EXPORT_ONLY:
            continue
        query = select(func.count()).select_from(model).where(model.tenant_id == _tenant())
        if model is Company:
            query = query.where(or_(Company.notes != "", Company.tag.is_not(None), Company.filtered_out.is_(True)))
        counts[model.__tablename__] = session.scalar(query) or 0
    return counts


# --------------------------------------------------------------------------- reading


@dataclass
class Archive:
    """A checked archive: its JSON read into memory, its CV PDFs left in the ZIP (``raw``,
    which must stay open until ``restore`` is done) and copied out one at a time."""

    manifest: dict
    data: dict[str, list[dict]]
    jobs: list[dict]
    raw: IO[bytes]
    cv_pdfs: dict[int, str] = field(default_factory=dict)
    """Exported CV id -> its PDF's member name."""

    def copy_pdf(self, cv_id: int, folder: Path) -> Path | None:
        """Stream the CV's PDF into ``folder``; ``None`` when the archive has none."""
        member = self.cv_pdfs.get(cv_id)
        if member is None:
            return None
        target = folder / member.rsplit("/", 1)[1]
        try:
            with zipfile.ZipFile(self.raw) as archive, archive.open(member) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out, COPY_CHUNK)
        except (zipfile.BadZipFile, OSError, EOFError) as exc:
            raise ArchiveError(f"{member} is damaged") from exc
        return target

    def counts(self) -> dict[str, int]:
        """Rows per table a restore writes (``jobs``: the jobs applied to)."""
        tables = [m.__tablename__ for m in EXPORTED if m.__tablename__ not in EXPORT_ONLY]
        return {table: len(self.data.get(table, [])) for table in tables} | {"jobs": len(self.jobs)}


def _known_revision(revision: str | None) -> bool:
    if not revision:
        return False
    try:
        return ScriptDirectory.from_config(alembic_config()).get_revision(revision) is not None
    except Exception:  # alembic raises several kinds for an unknown or malformed id
        return False


def read_archive(raw: IO[bytes]) -> Archive:
    """Open and check an uploaded archive (seekable ``raw``, kept open by the caller until
    the restore is done). Only the JSON files are read; sizes are checked against the ZIP's
    directory first (reading never yields more than a member's stated size). Raises
    ``ArchiveError``."""
    try:
        archive = zipfile.ZipFile(raw)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArchiveError("not a ZIP archive exported by Pica") from exc
    with archive:
        members = archive.infolist()
        if len(members) > MAX_MEMBERS:
            raise ArchiveError("the archive holds too many files")
        if sum(m.file_size for m in members) > MAX_UNCOMPRESSED_BYTES:
            raise ArchiveError("the archive is too large once unpacked")
        names = {m.filename for m in members if not m.is_dir()}
        for name in names:
            if name.startswith("/") or "\\" in name or ".." in name.split("/"):
                raise ArchiveError(f"unsafe path in the archive: {name}")
        if sum(m.file_size for m in members if not _CV_FILE.match(m.filename)) > MAX_DATA_BYTES:
            raise ArchiveError("the archive's data files are too large")
        if "manifest.json" not in names:
            raise ArchiveError("no manifest.json: not an archive exported by Pica")
        manifest = _load(archive, "manifest.json")
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise ArchiveError("manifest.json does not describe a Pica export")
        version = manifest.get("format_version")
        if not isinstance(version, int) or version < 1:
            raise ArchiveError("manifest.json has no valid format_version")
        if version > FORMAT_VERSION:
            raise ArchiveError("the archive comes from a newer version of Pica: update this one first")
        if not _known_revision(manifest.get("alembic_revision")):
            raise ArchiveError("the archive comes from a newer version of Pica: update this one first")

        known = {model.__tablename__ for model in EXPORTED}
        data: dict[str, list[dict]] = {}
        cv_pdfs: dict[int, str] = {}
        for name in sorted(names):
            if name in ("manifest.json", "account.json", "README.txt", JOBS_FILE):
                continue
            if match := _DATA_FILE.match(name):
                table = match.group(1)
                if table not in known:
                    raise ArchiveError(f"unknown data file in the archive: {name}")
                data[table] = _load_rows(archive, name)
            elif match := _CV_FILE.match(name):
                if int(match.group(1)) in cv_pdfs:
                    raise ArchiveError(f"more than one PDF for CV {match.group(1)}")
                cv_pdfs[int(match.group(1))] = name
            else:
                raise ArchiveError(f"unexpected file in the archive: {name}")
        jobs = _load_rows(archive, JOBS_FILE) if JOBS_FILE in names else []
    for table, rows in data.items():
        if any(not isinstance(row.get("id"), int | str) for row in rows):
            raise ArchiveError(f"data/{table}.json: every row needs an id")
    if any(not isinstance(job.get("id"), int) or not job.get("link") for job in jobs):
        raise ArchiveError(f"{JOBS_FILE}: every job needs an id and a link")
    return Archive(manifest=manifest, data=data, jobs=jobs, raw=raw, cv_pdfs=cv_pdfs)


def _load(archive: zipfile.ZipFile, name: str) -> Any:
    try:
        return json.loads(archive.read(name))
    except (ValueError, zipfile.BadZipFile) as exc:
        raise ArchiveError(f"{name} is not valid JSON") from exc


def _load_rows(archive: zipfile.ZipFile, name: str) -> list[dict]:
    rows = _load(archive, name)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ArchiveError(f"{name} must be a JSON array of objects")
    return rows


# --------------------------------------------------------------------------- restore


def _coerce(column: Any, value: Any) -> Any:
    """``value`` from the archive as ``column`` stores it; ``ValueError`` when it does not fit
    (a hand-edited archive)."""
    if value is None:
        return None
    kind = column.type
    if isinstance(kind, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(kind, Date):
        return date.fromisoformat(value)
    if isinstance(kind, Boolean):
        ok = isinstance(value, bool)
    elif isinstance(kind, Integer):
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif isinstance(kind, Float):
        ok = isinstance(value, int | float) and not isinstance(value, bool)
    elif isinstance(kind, String):  # Text too
        ok = isinstance(value, str)
    else:  # JSON
        ok = True
    if not ok:
        raise ValueError(f"unexpected {type(value).__name__}")
    return value


def _values(model: type, row: dict, table: str, drop: Iterable[str] = ()) -> dict[str, Any]:
    """The archive ``row`` as constructor arguments of ``model``: columns only (one dropped
    since the export is ignored), without ``id``/``tenant_id`` and ``drop``."""
    skip = {"id", "tenant_id", *OMITTED.get(table, ()), *drop}
    values = {}
    for column in model.__table__.columns:
        if column.name in skip or column.name not in row:
            continue
        try:
            values[column.name] = _coerce(column, row[column.name])
        except (TypeError, ValueError) as exc:
            raise ArchiveError(f"data/{table}.json: row {row.get('id')}: bad {column.name}") from exc
    return values


def _remap_roles(value: dict | None, roles: dict[int, int]) -> dict | None:
    """CV edits (``Application.cv_overrides``, ``GeneratedCV.overrides``) with their
    work-history ids remapped; edits of roles that are gone are dropped."""
    if not isinstance(value, dict):
        return value
    out = dict(value)
    for key in ("roles", "contexts", "techs", "tailored"):
        if isinstance(value.get(key), dict):
            out[key] = {str(roles[int(k)]): v for k, v in value[key].items() if _int(k) in roles}
    return out


def _remap_pipeline(value: dict | None, roles: dict[int, int]) -> dict | None:
    """A CV pipeline with the ``id`` of each listed role remapped (``None`` when gone)."""
    if not isinstance(value, dict):
        return value
    out = dict(value)
    for key in ("relevance", "main", "early"):
        if isinstance(value.get(key), list):
            out[key] = [
                {**entry, "id": roles.get(_int(entry.get("id")))} if isinstance(entry, dict) and "id" in entry else entry
                for entry in value[key]
            ]
    return out


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@dataclass
class _Restore:
    session: Session
    archive: Archive
    maps: dict[str, dict[Any, Any]] = field(default_factory=dict)

    def rows(self, model: type) -> list[dict]:
        rows = self.archive.data.get(model.__tablename__, [])
        return sorted(rows, key=lambda r: (str(type(r["id"])), r["id"]))

    def insert(
        self,
        model: type,
        drop: Iterable[str] = (),
        fix: Callable[[dict, dict], None] | None = None,
    ) -> list[Any]:
        """Insert the archive's rows of ``model``; ``fix(values, row)`` adjusts each one
        (remapping its references). Records ``old id -> new id`` in ``maps``."""
        table = model.__tablename__
        mapping = self.maps.setdefault(table, {})
        added = []
        for row in self.rows(model):
            values = _values(model, row, table, drop)
            if fix is not None:
                fix(values, row)
            obj = model(**values)
            self.session.add(obj)
            self.session.flush()
            mapping[row["id"]] = obj.id
            added.append(obj)
        return added

    def ref(self, table: str, old: Any, *, required: bool = False, what: str = "") -> Any:
        if old is None:
            return None
        new = self.maps.get(table, {}).get(old)
        if new is None and required:
            raise ArchiveError(f"{what} refers to {table} {old}, which is not in the archive")
        return new


def _wipe(session: Session, settings: Settings) -> list[Path]:
    """Delete the data a restore replaces; returns the folders of the deleted CVs."""
    tenant = _tenant()
    old_cvs = [cv_dir(settings, cv_id) for cv_id in session.scalars(select(GeneratedCV.id))]
    for model in (
        GmailProcessedMail,
        GmailInterviewMail,
        WorkJournalEntry,
        WorkJournalMonth,
        WorkHistoryEntry,
        ApplicationEvent,
        Application,
        GeneratedCV,
        ApplicationStatus,
        CandidateDetails,
        CVSettings,
        JobCategorySettings,
        SupportPrompt,
    ):
        session.execute(delete(model).where(model.tenant_id == tenant))
    session.execute(
        update(Company)
        .where(Company.tenant_id == tenant)
        .values(notes="", tag=None, filtered_out=False)
        .execution_options(synchronize_session=False)
    )
    return old_cvs


def _restore_jobs(r: _Restore) -> None:
    """Map each ``data/jobs.json`` entry to a parsed job here: the one with the same link
    when there is one (restoring on the same install), else a new manual job."""
    mapping = r.maps.setdefault("jobs", {})
    session = r.session
    for snap in r.archive.jobs:
        job = session.scalar(select(Job).where(Job.tenant_id == _tenant(), Job.link == snap["link"]))
        parsed = session.scalar(select(JobParseResult).where(JobParseResult.job_id == job.id)) if job else None
        if parsed is None:
            title, company_name, description = snap.get("title"), snap.get("company"), snap.get("description")
            if job is None:
                job = Job(
                    link=snap["link"],
                    source=manual_source(session),
                    html=manual.to_html(title or "", company_name or "", description or ""),
                )
                session.add(job)
                session.flush()
            company = session.get(Company, (_tenant(), snap["company_id"])) if snap.get("company_id") else None
            if company is None:
                company = company_for(session, company_name)
            parsed = JobParseResult(
                job_id=job.id,
                title=title,
                company_id=company.id if company else None,
                description=description,
                salary=snap.get("salary"),
                work_mode=snap.get("work_mode"),
                interview_steps=snap.get("interview_steps"),
                technologies=snap.get("technologies"),
            )
            session.add(parsed)
            session.flush()
        mapping[snap["id"]] = parsed.id


def _restore_companies(r: _Restore) -> None:
    """Tags, notes and the filter of the archive's companies (created when unknown here)."""
    for row in r.rows(Company):
        values = _values(Company, row, Company.__tablename__)
        company = r.session.get(Company, (_tenant(), row["id"]))
        if company is None:
            company = Company(id=str(row["id"]), name=values.get("name") or str(row["id"]))
            r.session.add(company)
        company.notes = values.get("notes") or ""
        company.tag = values.get("tag") if values.get("tag") in Company.TAGS else None
        company.filtered_out = bool(values.get("filtered_out"))
    r.session.flush()


def _restore_sources(r: _Restore) -> None:
    """Follow the same sources: ``enabled`` of the rows known here (the feed adds the others)."""
    for row in r.rows(ScrapeSource):
        if isinstance(row.get("enabled"), bool):
            r.session.execute(
                update(ScrapeSource)
                .where(ScrapeSource.tenant_id == _tenant(), ScrapeSource.key == row.get("key"))
                .values(enabled=row["enabled"])
                .execution_options(synchronize_session=False)
            )


def _restore_profile(r: _Restore) -> None:
    """The archive's latest candidate profile becomes the current one, unless the current one
    was built from the same work history. Older profiles are not restored, and none is
    deleted (job scores point at them)."""
    rows = r.rows(CandidateProfile)
    if not rows:
        return
    latest = rows[-1]
    current = r.session.scalar(select(CandidateProfile).order_by(CandidateProfile.id.desc()).limit(1))
    if current is not None and current.work_history_id == latest.get("work_history_id") and current.content:
        return
    r.session.add(CandidateProfile(**_values(CandidateProfile, latest, CandidateProfile.__tablename__)))


def _restore_gmail(r: _Restore) -> None:
    """The monitor's settings, keeping the current secret (the archive has none); a monitor
    without one gets a fresh secret and starts disabled, as its script needs updating."""
    rows = r.rows(GmailMonitorSettings)
    if not rows:
        return
    values = _values(GmailMonitorSettings, rows[-1], GmailMonitorSettings.__tablename__, drop=("next_run_at",))
    row = r.session.scalar(select(GmailMonitorSettings))
    if row is None:
        row = GmailMonitorSettings(secret=new_secret())
        r.session.add(row)
        values["enabled"] = False
    for key, value in values.items():
        setattr(row, key, value)


INTERRUPTED = "Not finished when the data was exported."


def restore(session: Session, settings: Settings, archive: Archive, *, dry_run: bool = False) -> dict[str, int]:
    """Replace the current tenant's data with ``archive``'s (see the module docstring), in one
    transaction; returns the restored row counts. With ``dry_run`` everything is done and then
    rolled back: the check behind the restore preview. Raises ``ArchiveError`` (nothing
    written) when the archive does not fit together, or the database error.

    Replaced: the work history and its journal, personal details, CV settings, job
    categories, application states, applications and their events, generated CVs (and their
    files), the Gmail monitor's mail log and the support prompt. Merged: company tags and
    notes (cleared on every company first), followed sources, the candidate profile (see
    ``_restore_profile``) and the Gmail monitor's settings (its secret stays). Never touched:
    the account, the LLM usage (``openrouter_usage``, which the allowance counts) and
    the job feed."""
    r = _Restore(session, archive)
    staging = settings.cv_root.resolve() / f".restore-{uuid.uuid4().hex}"
    staged: dict[Path, Path] = {}
    """Final CV folder -> its staged copy, moved in place once the restore is committed."""
    old_cvs: list[Path] = []
    try:
        old_cvs = _wipe(session, settings)
        _restore_companies(r)
        _restore_sources(r)
        _restore_jobs(r)

        def history(values: dict, row: dict) -> None:
            values.pop("application_id", None)
            if values.get("prefill_state") == WorkHistoryEntry.PREFILL_QUEUED:
                values["prefill_state"] = None
            # Exported before the work mode was a field of its own.
            if "work_mode" not in row and values.get("kind") == WorkHistoryEntry.KIND_JOB:
                values["work_mode"], values["location"] = split_location(values.get("location"))
            # And before the country was.
            if "country" not in row:
                values["location"], values["country"] = split_country(values.get("location"))

        entries = r.insert(WorkHistoryEntry, fix=history)
        roles = r.maps[WorkHistoryEntry.__tablename__]

        def journal(values: dict, row: dict) -> None:
            values["work_history_id"] = r.ref(
                "work_history", row.get("work_history_id"), required=True, what="a journal note"
            )

        r.insert(WorkJournalEntry, fix=journal)
        r.insert(WorkJournalMonth, fix=journal)
        r.insert(CandidateDetails)
        r.insert(CVSettings)
        r.insert(JobCategorySettings)
        r.insert(SupportPrompt)
        _restore_profile(r)
        _restore_gmail(r)
        r.insert(ApplicationStatus)

        def cv(values: dict, row: dict) -> None:
            values["job_parse_result_id"] = r.ref("jobs", row.get("job_parse_result_id"), required=True, what="a CV")
            values["base_cv_id"] = r.ref("generated_cvs", row.get("base_cv_id"))
            values["rq_job_id"] = None
            values["tex_path"] = values["pdf_path"] = None
            values["overrides"] = _remap_roles(values.get("overrides"), roles)
            values["pipeline"] = _remap_pipeline(values.get("pipeline"), roles)
            if values.get("status") in (GeneratedCV.STATUS_QUEUED, GeneratedCV.STATUS_RUNNING):
                values["status"], values["error"] = GeneratedCV.STATUS_FAILED, INTERRUPTED

        cvs = r.insert(GeneratedCV, fix=cv)
        old_ids = {new: old for old, new in r.maps["generated_cvs"].items()}
        for generated in cvs:
            old_id = old_ids[generated.id]
            if old_id not in archive.cv_pdfs:
                continue
            folder = cv_dir(settings, generated.id)
            stage = staging / str(generated.id)
            stage.mkdir(parents=True)
            staged[folder] = stage
            pdf = archive.copy_pdf(old_id, stage)
            generated.pdf_path = str(folder / pdf.name) if pdf else None

        def application(values: dict, row: dict) -> None:
            values["job_parse_result_id"] = r.ref(
                "jobs", row.get("job_parse_result_id"), required=True, what=f"application {row['id']}"
            )
            values["job_evaluation_id"] = None
            values["generated_cv_id"] = r.ref("generated_cvs", row.get("generated_cv_id"))
            values["cv_overrides"] = _remap_roles(values.get("cv_overrides"), roles)
            growth = values.get("career_growth")
            if isinstance(growth, dict) and growth.get("status") == "queued":
                values["career_growth"] = None

        applications = r.insert(Application, fix=application)

        def event(values: dict, row: dict) -> None:
            values["application_id"] = r.ref("applications", row.get("application_id"), required=True, what="an event")
            values["status_id"] = r.ref(
                "application_statuses", row.get("status_id"), required=True, what="an application event"
            )
            sheet = values.get("prep_sheet")
            if isinstance(sheet, dict):
                sheet = dict(sheet)
                if isinstance(sheet.get("text"), str):
                    sheet["text"] = remap_note_links(sheet["text"], roles, r.maps[WorkJournalEntry.__tablename__])
                if isinstance(sheet.get("answers"), dict):
                    notes = r.maps[WorkJournalEntry.__tablename__]
                    sheet["answers"] = {q: remap_note_links(str(a), roles, notes) for q, a in sheet["answers"].items()}
                if sheet.get("status") == "queued":
                    sheet = {**sheet, "status": "failed", "error": INTERRUPTED} if sheet.get("text") else None
                values["prep_sheet"] = sheet

        r.insert(ApplicationEvent, fix=event)

        apps = r.maps["applications"]
        old_entries = {new: old for old, new in roles.items()}
        rows = {row["id"]: row for row in r.rows(WorkHistoryEntry)}
        for entry in entries:
            entry.application_id = apps.get(rows[old_entries[entry.id]].get("application_id"))

        def mail(values: dict, row: dict) -> None:
            values["application_id"] = r.ref("applications", row.get("application_id"))

        r.insert(GmailProcessedMail, fix=mail)
        r.insert(GmailInterviewMail, fix=mail)

        for app in applications:
            decision = session.scalar(select(JobDecision).where(JobDecision.job_parse_result_id == app.job_parse_result_id))
            if decision is None:
                session.add(JobDecision(job_parse_result_id=app.job_parse_result_id, decision=JobDecision.ACCEPTED))
            else:
                decision.decision = JobDecision.ACCEPTED
        session.flush()
        if dry_run:
            session.rollback()
            shutil.rmtree(staging, ignore_errors=True)
            return archive.counts()
        session.commit()
    except Exception:
        session.rollback()
        shutil.rmtree(staging, ignore_errors=True)
        raise
    try:
        # Committed: the old CVs' files go, the restored ones take their folders (SQLite may
        # hand a new CV the id of a deleted one).
        for folder in old_cvs:
            shutil.rmtree(folder, ignore_errors=True)
        for folder, stage in staged.items():
            shutil.rmtree(folder, ignore_errors=True)
            folder.parent.mkdir(parents=True, exist_ok=True)
            stage.rename(folder)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return archive.counts()


def archive_bytes(session: Session, settings: Settings) -> bytes:
    """The archive in memory (tests and small accounts)."""
    buffer = io.BytesIO()
    write_archive(session, settings, buffer)
    return buffer.getvalue()
