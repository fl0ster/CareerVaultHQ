from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"]
    assert body["version"]


def test_build_api_router_takes_another_auth_router_and_extra_routes():
    """A deployment composes its own API from the app's routes (``app.api.build_api_router``)."""
    from fastapi import APIRouter
    from fastapi.testclient import TestClient

    from app.api import build_api_router
    from app.main import create_app

    auth_router, extra = APIRouter(), APIRouter()
    auth_router.get("/state")(lambda: {"custom": True})
    extra.get("/ping")(lambda: {"pong": True})
    client = TestClient(create_app(build_api_router(auth_router, [(extra, "/extra")])))
    assert client.get("/api/auth/state").json() == {"custom": True}
    assert client.get("/api/extra/ping").json() == {"pong": True}
    assert client.get("/api/work-history").status_code == 401
