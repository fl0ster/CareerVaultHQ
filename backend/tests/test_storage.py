"""Files on S3, one tenant's apart from another's (``app.storage``).

``FakeS3`` plays the bucket together with the ``pica-files`` role's policy
(deploy/aws/terraform/files.tf): a client acting as tenant T may only touch ``<kind>/T/*``.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import storage
from app.config import Settings, get_settings
from app.main import app
from app.models import GeneratedCV, Job, JobParseResult, User
from app.storage import LocalStorage, S3Storage, StorageError, TenantCredentials, get_storage
from app.tenancy import tenant_context
from tests.conftest import as_tenant, ensure_source, sign_up
from tests.cv_pdf import make_pdf

ROLE = "arn:aws:iam::123456789012:role/pica-files"


class S3Error(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def iter_chunks(self, size: int):
        for i in range(0, len(self.data), size):
            yield self.data[i : i + size]


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, str]] = []

    def client_for(self, tenant: str) -> "FakeS3Client":
        return FakeS3Client(self, tenant)


class FakeS3Client:
    def __init__(self, s3: FakeS3, tenant: str) -> None:
        self.s3, self.tenant = s3, tenant

    def _check(self, operation: str, key: str) -> None:
        self.s3.calls.append((self.tenant, operation, key))
        parts = key.split("/")
        if len(parts) < 3 or parts[1] != self.tenant:
            raise S3Error("AccessDenied")

    def upload_file(self, filename, bucket, key):
        self._check("put", key)
        self.s3.objects[key] = Path(filename).read_bytes()

    def download_file(self, bucket, key, filename):
        self._check("get", key)
        if key not in self.s3.objects:
            raise S3Error("404")
        Path(filename).write_bytes(self.s3.objects[key])

    def get_object(self, Bucket, Key):  # noqa: N803 (boto3's names)
        self._check("get", Key)
        if Key not in self.s3.objects:
            raise S3Error("NoSuchKey")
        return {"Body": FakeBody(self.s3.objects[Key])}

    def delete_object(self, Bucket, Key):  # noqa: N803
        self._check("delete", Key)
        self.s3.objects.pop(Key, None)


@pytest.fixture
def s3() -> FakeS3:
    return FakeS3()


@pytest.fixture
def roots(tmp_path) -> Settings:
    return Settings(
        latex_upload_root=tmp_path / "uploads",
        latex_jobs_root=tmp_path / "jobs",
        cv_root=tmp_path / "cv",
        cv_import_upload_root=tmp_path / "cv_import",
    )


@pytest.fixture
def store(roots, s3) -> S3Storage:
    return S3Storage("pica-files", roots, s3.client_for)


def files_under(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*") if p.is_file()] if folder.exists() else []


# --- keys ---------------------------------------------------------------------------------


def test_keys_carry_the_current_tenant(store, roots):
    with tenant_context("alice"):
        assert store.key(roots.cv_root / "5" / "cv.pdf") == "cv/alice/5/cv.pdf"
        assert store.key(roots.latex_upload_root / "ab" / "doc.tex") == "latex_upload/alice/ab/doc.tex"
        assert store.key(roots.latex_jobs_root / "ab" / "doc.pdf") == "latex_jobs/alice/ab/doc.pdf"
        assert store.key(roots.cv_import_upload_root / "cd" / "cv.pdf") == "cv_import/alice/cd/cv.pdf"
    assert store.key(roots.cv_root / "5" / "cv.pdf") == "cv/default/5/cv.pdf"


def test_a_path_outside_the_roots_is_refused(store, roots, tmp_path):
    for path in (tmp_path / "elsewhere" / "x.pdf", roots.cv_root, roots.cv_root / "5" / ".." / ".." / "secret"):
        with pytest.raises(StorageError):
            store.key(path)


@pytest.mark.parametrize("tenant", ["", "a/b", "../alice", "x" * 65, "ten ant"])
def test_a_tenant_id_unfit_for_a_key_is_refused(store, roots, tenant):
    with tenant_context(tenant), pytest.raises(StorageError):
        store.key(roots.cv_root / "5" / "cv.pdf")


def test_the_same_path_is_a_different_object_for_each_tenant(store, roots, s3):
    pdf = roots.cv_root / "5" / "cv.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"alice's CV")
    with tenant_context("alice"):
        store.push(pdf)
    with tenant_context("bob"), pytest.raises(HTTPException) as missing:
        store.response(pdf, "application/pdf", "cv.pdf")
    assert missing.value.status_code == 404
    assert s3.calls[-1] == ("bob", "get", "cv/bob/5/cv.pdf")


def test_a_key_the_role_refuses_is_not_found(store, roots, s3, monkeypatch):
    s3.objects["cv/alice/5/cv.pdf"] = b"alice's CV"
    with pytest.raises(S3Error, match="AccessDenied"):
        s3.client_for("bob").get_object(Bucket="pica-files", Key="cv/alice/5/cv.pdf")
    # Were the app to build alice's key while acting as bob, S3 refuses, and that is a 404.
    monkeypatch.setattr(store, "key", lambda path: "cv/alice/5/cv.pdf")
    with tenant_context("bob"), pytest.raises(HTTPException) as refused:
        store.response(roots.cv_root / "5" / "cv.pdf", "application/pdf", "cv.pdf")
    assert refused.value.status_code == 404


# --- moving files -------------------------------------------------------------------------


def test_push_uploads_and_leaves_nothing_on_disk(store, roots, s3):
    tex = roots.latex_upload_root / "ab" / "doc.tex"
    tex.parent.mkdir(parents=True)
    tex.write_text("\\documentclass{article}")
    store.push(tex)
    assert s3.objects == {"latex_upload/default/ab/doc.tex": b"\\documentclass{article}"}
    assert not (roots.latex_upload_root / "ab").exists()


def test_a_failed_push_still_leaves_nothing_on_disk(store, roots):
    pdf = roots.cv_import_upload_root / "cd" / "cv.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF")
    with tenant_context("a/b"), pytest.raises(StorageError):
        store.push(pdf)
    assert files_under(roots.cv_import_upload_root) == []


def test_fetched_brings_a_file_back_for_the_block_only(store, roots, s3):
    s3.objects["cv_import/alice/cd/cv.pdf"] = b"%PDF-1.4"
    path = roots.cv_import_upload_root / "cd" / "cv.pdf"
    with tenant_context("alice"):
        with store.fetched(path) as local:
            assert local.read_bytes() == b"%PDF-1.4"
        assert not path.exists()
        store.remove(path)
    assert s3.objects == {}


def test_fetching_a_missing_file_raises(store, roots):
    with pytest.raises(StorageError), store.fetched(roots.cv_import_upload_root / "cd" / "cv.pdf"):
        pass


def test_publishing_uploads_a_jobs_folder_and_removes_it(store, roots, s3):
    folder = roots.cv_root / "7"
    with tenant_context("alice"), store.publishing(folder):
        folder.mkdir(parents=True)
        (folder / "cv.tex").write_text("tex")
        (folder / "cv.pdf").write_bytes(b"pdf")
    assert s3.objects == {"cv/alice/7/cv.pdf": b"pdf", "cv/alice/7/cv.tex": b"tex"}
    assert not folder.exists()


def test_a_failed_job_publishes_nothing_and_leaves_nothing(store, roots, s3):
    folder = roots.cv_root / "7"
    with pytest.raises(RuntimeError), store.publishing(folder):
        folder.mkdir(parents=True)
        (folder / "cv.tex").write_text("tex")
        raise RuntimeError("pdflatex failed")
    assert s3.objects == {} and not folder.exists()


def test_a_download_streams_from_s3(store, roots, s3):
    s3.objects["cv/default/5/cv.pdf"] = b"x" * 200_000
    response = store.response(roots.cv_root / "5" / "cv.pdf", "application/pdf", "Jane Doe CV.pdf")
    assert response.media_type == "application/pdf"
    assert response.headers["content-disposition"].startswith('attachment; filename="Jane Doe CV.pdf"')
    assert files_under(roots.cv_root) == []


# --- credentials --------------------------------------------------------------------------


class FakeSts:
    def __init__(self, lifetime: timedelta = timedelta(minutes=15)) -> None:
        self.calls: list[dict] = []
        self.lifetime = lifetime

    def assume_role(self, **kwargs):
        self.calls.append(kwargs)
        n = len(self.calls)
        return {
            "Credentials": {
                "AccessKeyId": f"AK{n}",
                "SecretAccessKey": f"secret{n}",
                "SessionToken": f"token{n}",
                "Expiration": datetime.now(UTC) + self.lifetime,
            }
        }


def test_the_files_role_is_assumed_per_tenant_with_its_tag(monkeypatch):
    sts, made = FakeSts(), []
    credentials = TenantCredentials(ROLE, sts=sts, make_client=lambda *a, **kw: made.append(kw) or len(made))

    assert credentials("alice") == credentials("alice") == 1  # cached
    assert credentials("bob") == 2
    assert [c["Tags"] for c in sts.calls] == [[{"Key": "tenant", "Value": "alice"}], [{"Key": "tenant", "Value": "bob"}]]
    assert {c["RoleArn"] for c in sts.calls} == {ROLE}
    assert "alice" not in sts.calls[0]["RoleSessionName"]  # the tag scopes it, the name is only a label
    assert [kw["aws_session_token"] for kw in made] == ["token1", "token2"]


def test_credentials_are_renewed_before_they_expire():
    sts = FakeSts(lifetime=timedelta(seconds=storage.CREDENTIALS_MARGIN - 1))
    credentials = TenantCredentials(ROLE, sts=sts, make_client=lambda *a, **kw: object())
    credentials("alice")
    credentials("alice")
    assert len(sts.calls) == 2


def test_get_storage(roots):
    assert isinstance(get_storage(roots), LocalStorage)
    with pytest.raises(StorageError, match="FILES_ROLE_ARN"):
        get_storage(roots.model_copy(update={"storage_bucket": "pica-files"}))
    s3_storage = get_storage(roots.model_copy(update={"storage_bucket": "pica-files", "files_role_arn": ROLE}))
    assert isinstance(s3_storage, S3Storage) and s3_storage.bucket == "pica-files"


def test_local_storage_keeps_files_where_they_are(tmp_path):
    local = LocalStorage()
    folder = tmp_path / "cv" / "7"
    with local.publishing(folder) as out:
        out.mkdir(parents=True)
        (out / "cv.pdf").write_bytes(b"pdf")
    local.push(folder / "cv.pdf")
    with local.fetched(folder / "cv.pdf") as path:
        assert path.read_bytes() == b"pdf"
    assert (folder / "cv.pdf").is_file()
    local.remove(folder / "cv.pdf")
    assert not (folder / "cv.pdf").exists()


# --- through the API ----------------------------------------------------------------------


@pytest.fixture
def on_s3(client, s3, monkeypatch):
    """The API with ``STORAGE_BUCKET``, reaching ``s3`` as the current tenant."""
    monkeypatch.setattr(storage, "_tenant_credentials", lambda arn: s3.client_for)
    settings = app.dependency_overrides[get_settings]().model_copy(
        update={"storage_bucket": "pica-files", "files_role_arn": ROLE}
    )
    app.dependency_overrides[get_settings] = lambda: settings
    return settings


def test_a_cv_is_served_to_its_owner_only(managed, on_s3, s3, db_session):
    alice, bob = sign_up("alice"), sign_up("bob")
    tenant = db_session.scalar(select(User.tenant_id).where(User.username == "alice"))
    with as_tenant(tenant) as session:
        job = Job(link="https://example.com/jobs/1", source=ensure_source(session))
        parsed = JobParseResult(job=job, title="Dev", description="Desc")
        cv = GeneratedCV(job_parse_result=parsed, status="finished")
        session.add_all([job, parsed, cv])
        session.flush()
        cv.pdf_path = str(on_s3.cv_root / str(cv.id) / "cv.pdf")
        session.commit()
        cv_id = cv.id
    s3.objects[f"cv/{tenant}/{cv_id}/cv.pdf"] = b"%PDF alice"

    own = alice.get(f"/api/cv/{cv_id}/pdf")
    assert own.status_code == 200 and own.content == b"%PDF alice"
    assert bob.get(f"/api/cv/{cv_id}/pdf").status_code == 404
    assert {who for who, _, _ in s3.calls} == {tenant}  # bob's request never reached S3
    assert files_under(on_s3.cv_root) == []


def test_a_cv_import_upload_goes_to_s3(client, on_s3, s3, fake_queue):
    response = client.post("/api/cv-import", files={"file": ("cv.pdf", make_pdf(), "application/pdf")})
    assert response.status_code == 202
    (key,) = s3.objects
    path = Path(fake_queue.jobs[0].args[0])
    assert key == f"cv_import/default/{path.parent.name}/cv.pdf"
    assert files_under(on_s3.cv_import_upload_root) == []


def test_a_latex_upload_goes_to_s3(client, on_s3, s3, fake_queue):
    response = client.post("/api/latex/compile", files={"file": ("doc.tex", b"\\documentclass{article}", "text/x-tex")})
    assert response.status_code == 202
    (key,) = s3.objects
    assert key.startswith("latex_upload/default/") and key.endswith("/doc.tex")
    assert fake_queue.jobs[0].kwargs["stored"] is True
    assert files_under(on_s3.latex_upload_root) == []
