from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.spa import IMMUTABLE, REVALIDATE, mount_spa


def _client(tmp_path: Path) -> TestClient:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>app</title>")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log('app')")
    (tmp_path / "favicon.png").write_bytes(b"png")
    app = FastAPI()
    mount_spa(app, tmp_path, "/api")
    return TestClient(app)


def test_hashed_assets_are_cached_for_good(tmp_path: Path) -> None:
    response = _client(tmp_path).get("/assets/index-abc123.js")
    assert response.status_code == 200
    assert response.headers["cache-control"] == IMMUTABLE


def test_missing_asset_is_not_found(tmp_path: Path) -> None:
    assert _client(tmp_path).get("/assets/missing.js").status_code == 404


def test_index_is_always_revalidated(tmp_path: Path) -> None:
    client = _client(tmp_path)
    for path in ("/", "/index.html", "/applications/12", "/login", "/signup", "/about", "/app"):
        response = client.get(path)
        assert response.status_code == 200
        assert "<title>app</title>" in response.text
        assert response.headers["cache-control"] == REVALIDATE


def test_other_root_files_keep_default_caching(tmp_path: Path) -> None:
    response = _client(tmp_path).get("/favicon.png")
    assert response.status_code == 200
    assert "cache-control" not in response.headers
