"""The user's whole account as one ZIP archive (``app.services.account_export``).

* ``GET /api/account/export``: download the archive.
* ``POST /api/account/import/preview`` with a multipart ``file``: check the archive by
  restoring it and rolling back; returns what it holds next to what the account holds now.
* ``POST /api/account/import`` with the same file: replace the account's data with it.

Both imports answer ``413`` for a file over ``MAX_ARCHIVE_BYTES`` and ``422`` (nothing
written) for one that cannot be restored.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from datetime import date
from typing import IO, Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.services import account_export
from app.services.account_export import MAX_ARCHIVE_BYTES, ArchiveError

router = APIRouter()

CHUNK = 1024 * 1024


@router.get("/export")
def export_account(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StreamingResponse:
    """Everything stored for the signed-in user, as ``careervault-export-<date>.zip``."""
    buffer = tempfile.SpooledTemporaryFile(max_size=16 * CHUNK)
    account_export.write_archive(session, settings, buffer)
    size = buffer.tell()
    buffer.seek(0)

    def chunks() -> Iterator[bytes]:
        with buffer:
            while chunk := buffer.read(CHUNK):
                yield chunk

    filename = f"careervault-export-{date.today().isoformat()}.zip"
    return StreamingResponse(
        chunks(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Content-Length": str(size)},
    )


class RestorePreview(BaseModel):
    exported_at: str | None
    app_version: str | None
    incoming: dict[str, int]
    """Rows per table in the archive (``jobs``: the jobs applied to)."""
    current: dict[str, int]
    """Rows per table the account holds now, which a restore replaces."""


class RestoreResult(BaseModel):
    restored: dict[str, int]


def _read_upload(file: UploadFile) -> IO[bytes]:
    """The upload in a seekable temporary file; ``413`` past ``MAX_ARCHIVE_BYTES``."""
    out = tempfile.SpooledTemporaryFile(max_size=16 * CHUNK)
    size = 0
    while chunk := file.file.read(CHUNK):
        size += len(chunk)
        if size > MAX_ARCHIVE_BYTES:
            out.close()
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"the archive is larger than {MAX_ARCHIVE_BYTES} bytes")
        out.write(chunk)
    if size == 0:
        out.close()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "the uploaded file is empty")
    out.seek(0)
    return out


def _restore(
    session: Session, settings: Settings, file: UploadFile, *, dry_run: bool
) -> tuple[account_export.Archive, dict]:
    with _read_upload(file) as raw:
        try:
            archive = account_export.read_archive(raw)
        except ArchiveError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    current = account_export.current_counts(session)
    try:
        restored = account_export.restore(session, settings, archive, dry_run=dry_run)
    except ArchiveError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "the archive's data does not fit together; nothing was changed"
        ) from exc
    return archive, {"current": current, "restored": restored}


@router.post("/import/preview", response_model=RestorePreview)
def preview_import(
    file: Annotated[UploadFile, File(description="An archive from GET /api/account/export")],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RestorePreview:
    """Check the archive (a full restore, rolled back) and compare it with the account."""
    archive, counts = _restore(session, settings, file, dry_run=True)
    return RestorePreview(
        exported_at=archive.manifest.get("exported_at"),
        app_version=archive.manifest.get("app_version"),
        incoming=counts["restored"],
        current=counts["current"],
    )


@router.post("/import", response_model=RestoreResult)
def import_account(
    file: Annotated[UploadFile, File(description="An archive from GET /api/account/export")],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RestoreResult:
    """Replace the account's data with the archive's (see ``account_export.restore``)."""
    _, counts = _restore(session, settings, file, dry_run=False)
    return RestoreResult(restored=counts["restored"])
