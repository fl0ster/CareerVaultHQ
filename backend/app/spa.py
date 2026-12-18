"""Serve the built React/Vite frontend as a single-page application.

Static assets under ``frontend/dist`` are served directly. Any other
non-API GET request falls back to ``index.html`` so client-side routing
works on hard refresh. If the dist folder does not exist (e.g. during
development when Vite serves the frontend itself) nothing is mounted.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

# Vite puts a content hash in every file name under ``assets/``: a changed file gets a new name,
# so browsers may keep them for good without asking again.
IMMUTABLE = "public, max-age=31536000, immutable"
# ``index.html`` names the current assets: always check it, so a new deploy is picked up at once.
REVALIDATE = "no-cache"


class HashedAssets(StaticFiles):
    """Static files whose names change with their content, cached by browsers for a year."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = IMMUTABLE
        return response


def mount_spa(app: FastAPI, dist_dir: Path, api_prefix: str) -> None:
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        return

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", HashedAssets(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(request: Request, full_path: str):
        if full_path.startswith(api_prefix.lstrip("/")):
            raise HTTPException(status_code=404)

        candidate = (dist_dir / full_path).resolve()
        if (
            full_path
            and candidate.is_relative_to(dist_dir.resolve())
            and candidate.is_file()
            and candidate != index_file.resolve()
        ):
            return FileResponse(candidate)

        return FileResponse(index_file, headers={"Cache-Control": REVALIDATE})
