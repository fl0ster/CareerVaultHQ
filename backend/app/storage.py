"""Where uploaded and generated files live: local folders, or S3 in the serverless managed
service (docs/managed-aws.md).

The API and the worker read and write files under four roots: ``latex_upload_root``,
``latex_jobs_root``, ``cv_root`` and ``cv_import_upload_root``. Self-hosted, these are
folders on the shared ``/data`` volume, and ``LocalStorage`` does nothing. On Lambda,
``/tmp`` belongs to one container, so ``S3Storage`` moves the files through S3:

* ``push(path)``: a file just written goes to S3, and the local copy is deleted;
* ``fetched(path)``: a file is brought back for the length of a ``with`` block;
* ``publishing(folder)``: the files a job writes there go to S3 when it succeeds, and the
  folder is deleted either way;
* ``response(path, ...)``: a download streams from S3, never touching the disk;
* ``remove(path)``: delete.

Nothing stays on a Lambda's disk, which may serve another tenant next.

**One tenant never reaches another's files.** The key of ``<root>/<rest>`` is
``<kind>/<tenant>/<rest>``. ``kind`` names the root and ``tenant`` is ``current_tenant``;
neither comes from a request. S3 is reached only through ``files_role_arn``, assumed per
tenant with the session tag ``tenant``. That role may only touch
``<kind>/${aws:PrincipalTag/tenant}/*``, so even a wrong key from a bug is refused by S3
(``deploy/aws/terraform/files.tf``). The routes also load each file's row under row-level
security first.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import HTTPException, status
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.config import Settings, get_settings
from app.tenancy import current_tenant

log = logging.getLogger(__name__)

ROOTS = {
    "latex_upload": "latex_upload_root",
    "latex_jobs": "latex_jobs_root",
    "cv": "cv_root",
    "cv_import": "cv_import_upload_root",
}
"""Key prefix (the S3 "kind") → the setting holding the local root."""

TENANT_ID = re.compile(r"[A-Za-z0-9_.:=+@-]{1,64}")
"""What a tenant id may contain to be a key part and an STS session tag value."""
CREDENTIALS_MARGIN = 300
"""Assumed-role credentials are renewed this many seconds before they expire."""


class StorageError(RuntimeError):
    pass


def _disposition(filename: str) -> str:
    ascii_name = filename.encode("ascii", "replace").decode().replace('"', "")
    return f"attachment; filename=\"{ascii_name}\"; filename*=utf-8''{quote(filename)}"


class LocalStorage:
    """The files stay where they are written (self-hosted, docker compose)."""

    def push(self, path: Path) -> None:
        pass

    @contextmanager
    def fetched(self, path: Path) -> Iterator[Path]:
        yield path

    @contextmanager
    def publishing(self, folder: Path) -> Iterator[Path]:
        yield folder

    def remove(self, path: Path) -> None:
        path.unlink(missing_ok=True)

    def response(self, path: Path, media_type: str, filename: str) -> Response:
        if not path.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found on disk")
        return FileResponse(path, media_type=media_type, filename=filename)


def tenant_id() -> str:
    tenant = current_tenant.get()
    if not TENANT_ID.fullmatch(tenant):
        raise StorageError(f"tenant id {tenant!r} can't be used in a storage key")
    return tenant


ClientFactory = Callable[[str], Any]
"""``tenant -> boto3 S3 client`` acting as that tenant only."""


class S3Storage:
    def __init__(self, bucket: str, settings: Settings, client_for: ClientFactory) -> None:
        self.bucket = bucket
        self.roots = {kind: Path(getattr(settings, name)).resolve() for kind, name in ROOTS.items()}
        self._client_for = client_for

    def key(self, path: Path) -> str:
        """``<kind>/<current tenant>/<path under its root>``; a path outside every root raises."""
        path = Path(path).resolve()
        for kind, root in self.roots.items():
            if path.is_relative_to(root) and path != root:
                return f"{kind}/{tenant_id()}/{path.relative_to(root).as_posix()}"
        raise StorageError(f"{path} is under no storage root")

    def _client(self) -> Any:
        return self._client_for(tenant_id())

    def push(self, path: Path) -> None:
        path = Path(path)
        try:
            self._client().upload_file(str(path), self.bucket, self.key(path))
        finally:
            path.unlink(missing_ok=True)
            _remove_empty(path.parent, self.roots.values())

    @contextmanager
    def fetched(self, path: Path) -> Iterator[Path]:
        path = Path(path)
        key = self.key(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._client().download_file(self.bucket, key, str(path))
        except Exception as exc:
            raise StorageError(f"could not fetch {key}: {exc}") from exc
        try:
            yield path
        finally:
            path.unlink(missing_ok=True)
            _remove_empty(path.parent, self.roots.values())

    @contextmanager
    def publishing(self, folder: Path) -> Iterator[Path]:
        folder = Path(folder)
        self.key(folder / "_")  # a folder under a root, before any work starts
        try:
            yield folder
            if folder.is_dir():
                client = self._client()
                for file in sorted(p for p in folder.rglob("*") if p.is_file()):
                    client.upload_file(str(file), self.bucket, self.key(file))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            _remove_empty(folder.parent, self.roots.values())

    def remove(self, path: Path) -> None:
        self._client().delete_object(Bucket=self.bucket, Key=self.key(Path(path)))
        Path(path).unlink(missing_ok=True)

    def response(self, path: Path, media_type: str, filename: str) -> Response:
        key = self.key(Path(path))
        try:
            body = self._client().get_object(Bucket=self.bucket, Key=key)["Body"]
        except Exception as exc:
            if _is_missing(exc):
                raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found") from exc
            raise
        return StreamingResponse(
            body.iter_chunks(64 * 1024),
            media_type=media_type,
            headers={"Content-Disposition": _disposition(filename)},
        )


def _is_missing(exc: Exception) -> bool:
    """A missing object: S3 says 403 rather than 404 to a role that may not list the bucket,
    which the files role may not (it would see other tenants' keys)."""
    code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
    if code in ("AccessDenied", "403"):
        log.warning("S3 refused a read (a missing file, or the files role's policy): %s", exc)
        return True
    return code in ("NoSuchKey", "404", "NotFound")


def _remove_empty(folder: Path, roots) -> None:
    """Delete ``folder`` and its parents while empty, stopping at a storage root."""
    roots = {Path(r).resolve() for r in roots}
    folder = folder.resolve()
    while folder not in roots and any(folder.is_relative_to(r) for r in roots):
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent


class TenantCredentials:
    """S3 clients that act as one tenant: ``files_role_arn`` assumed with the session tag
    ``tenant``, cached per tenant until shortly before the credentials expire."""

    def __init__(self, role_arn: str, sts: Any = None, make_client: Callable[..., Any] | None = None) -> None:
        self.role_arn = role_arn
        self._sts = sts
        self._make_client = make_client
        self._clients: dict[str, tuple[float, Any]] = {}

    def __call__(self, tenant: str) -> Any:
        cached = self._clients.get(tenant)
        if cached and cached[0] > time.time():
            return cached[1]
        sts, make = self._sts, self._make_client
        if sts is None or make is None:
            import boto3  # the "aws" extra

            sts, make = sts or boto3.client("sts"), make or boto3.client
        session_name = "pica-" + hashlib.sha256(tenant.encode()).hexdigest()[:16]
        creds = sts.assume_role(
            RoleArn=self.role_arn,
            RoleSessionName=session_name,
            Tags=[{"Key": "tenant", "Value": tenant}],
            DurationSeconds=900,
        )["Credentials"]
        client = make(
            "s3",
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
        )
        expires = creds["Expiration"].timestamp() if hasattr(creds["Expiration"], "timestamp") else time.time() + 900
        self._clients[tenant] = (expires - CREDENTIALS_MARGIN, client)
        return client


@lru_cache
def _tenant_credentials(role_arn: str) -> TenantCredentials:
    return TenantCredentials(role_arn)


def get_storage(settings: Settings | None = None) -> LocalStorage | S3Storage:
    settings = settings or get_settings()
    if not settings.storage_bucket:
        return LocalStorage()
    if not settings.files_role_arn:
        raise StorageError("STORAGE_BUCKET needs FILES_ROLE_ARN: files are only reached per tenant")
    return S3Storage(settings.storage_bucket, settings, _tenant_credentials(settings.files_role_arn))
