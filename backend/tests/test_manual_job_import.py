"""``POST /api/jobs/manual/import``: the scraper fetches and parses the page
(``POST /v1/extract``); nothing is stored."""

from app.integrations.scraper import ScraperError
from app.integrations.scraper.models import CompanyRef, Extracted


def test_import_endpoint_returns_fields_without_storing(client, fake_queue, scraper):
    scraper.extracted = Extracted(
        title="Senior Python Developer",
        company=CompanyRef(id="acme", name="Acme"),
        company_raw="Acme Inc.",
        description="Build our platform.",
        source=None,
    )
    res = client.post("/api/jobs/manual/import", json={"link": "https://careers.acme.example/jobs/1"})
    assert res.status_code == 200, res.text
    assert res.json() == {
        "title": "Senior Python Developer",
        "company": "Acme Inc.",
        "description": "Build our platform.",
        "source": None,
    }
    assert ("extract", "https://careers.acme.example/jobs/1") in scraper.calls
    assert fake_queue.jobs == []
    assert client.get("/api/jobs/raw/1").status_code == 404  # nothing stored


def test_import_endpoint_passes_on_rejected_links(client, scraper):
    scraper.extracted = ScraperError("HTTP 422", status_code=422, detail="private address")
    res = client.post("/api/jobs/manual/import", json={"link": "http://127.0.0.1/"})
    assert res.status_code == 422 and res.json()["detail"] == "private address"


def test_import_endpoint_reports_fetch_failures(client, scraper):
    assert client.post("/api/jobs/manual/import", json={"link": "https://x.io/1"}).status_code == 502
    scraper.down = True
    assert client.post("/api/jobs/manual/import", json={"link": "https://x.io/1"}).status_code == 502


def test_import_endpoint_rejects_empty_pages(client, scraper):
    scraper.extracted = Extracted(title="", description="")
    assert client.post("/api/jobs/manual/import", json={"link": "https://x.io/1"}).status_code == 422
