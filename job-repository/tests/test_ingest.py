"""``/v1/ingest``: only the scraper's token pushes; pages are parsed, deduplicated and stored."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from careervault_job_repository.config import Settings
from careervault_job_repository.ingest import same_company_offers
from careervault_job_repository.store import Posting, Source
from tests.conftest import INGEST, page, write_source

A = "https://jobs.example.com/a"
B = "https://jobs.example.com/b"


def _push(client, link, html, source="fake"):
    return client.post("/v1/ingest/postings", json={"source": source, "link": link, "html": html}, headers=INGEST)


def test_ingest_needs_the_ingest_token(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "feed")
    body = {"source": "fake", "link": A, "html": "x"}
    assert client.post("/v1/ingest/postings", json=body).status_code == 401
    assert client.post("/v1/ingest/postings", json=body, headers={"Authorization": "Bearer feed"}).status_code == 401
    assert client.post("/v1/ingest/sources/fake/seen", json={"links": []}).status_code == 401
    assert client.put("/v1/ingest/sources/fake", json={"name": "Fake"}).status_code == 401


def test_without_a_configured_token_one_is_generated_into_the_file(tmp_path):
    settings = Settings(ingest_token="", ingest_token_file=tmp_path / "data" / "ingest-token")
    token = settings.effective_ingest_token()
    assert len(token) >= 32 and settings.effective_ingest_token() == token
    assert (tmp_path / "data" / "ingest-token").stat().st_mode & 0o777 == 0o600


def test_pushed_page_is_parsed_with_the_source_module(client, session, sources_dir):
    write_source(sources_dir)
    assert _push(client, A, page("Backend Dev", "ACME S.A.")).json()["status"] == "new"
    posting = session.scalar(select(Posting))
    assert (posting.title, posting.company.name, posting.company_key) == ("Backend Dev", "ACME S.A.", "acme")
    assert posting.salary["min"] == 10000 and posting.work_mode == "remote"
    assert posting.html.startswith("title:")
    assert session.get(Source, "fake").name == "fake"  # placeholder until the scraper reports it
    assert _push(client, A, page("Backend Dev", "ACME")).json() == {"status": "known", "id": posting.id}


def test_unknown_source_falls_back_to_the_generic_parser(client, session):
    html = "<html><head><title>Data Engineer | Acme</title></head><body><h1>Data Engineer</h1></body></html>"
    assert _push(client, A, html, source="dropin").json()["status"] == "new"
    assert session.scalar(select(Posting)).title == "Data Engineer"


def test_same_offer_under_another_link_is_a_duplicate(client, session, sources_dir):
    write_source(sources_dir)
    assert _push(client, A, page("Dev ", "ACME")).json()["status"] == "new"
    assert _push(client, B, page("dev", "Acme S.A.")).json() == {"status": "duplicate", "id": None}
    assert _push(client, B, page("Dev", "Other")).json()["status"] == "new"


def test_unparseable_page_is_kept_but_not_served(client, session, sources_dir):
    write_source(sources_dir)
    assert _push(client, A, "BROKEN").json()["status"] == "new"
    assert session.scalar(select(Posting)).parse_error == "ValueError: no title"
    assert client.get("/v1/postings").json()["items"] == []


def test_seen_returns_unknown_links_and_refreshes_known(client, session, sources_dir):
    write_source(sources_dir)
    _push(client, A, page("Dev", "ACME"))
    old = datetime.now(UTC) - timedelta(days=10)
    session.execute(Posting.__table__.update().values(last_seen_at=old))
    session.commit()
    res = client.post("/v1/ingest/sources/fake/seen", json={"links": [A, B, B]}, headers=INGEST)
    assert res.json() == {"unknown": [B]}
    session.expire_all()
    assert session.scalar(select(Posting)).last_seen_at.replace(tzinfo=UTC) > old


def test_seen_does_not_prune(client, session, sources_dir):
    """Pruning a big backlog inside the request timed the scraper out; a background pass does it."""
    write_source(sources_dir)
    _push(client, A, page("Dev", "ACME"))
    session.execute(Posting.__table__.update().values(last_seen_at=datetime.now(UTC) - timedelta(days=40)))
    session.commit()
    res = client.post("/v1/ingest/sources/fake/seen", json={"links": [B]}, headers=INGEST)
    assert res.json() == {"unknown": [B]}
    session.expire_all()
    assert session.scalar(select(Posting)) is not None


def test_pushed_page_gets_a_role_category(client, session, sources_dir):
    write_source(sources_dir)
    _push(client, A, page("QA Engineer", "ACME"))
    _push(client, B, page("Ślusarz", "ACME"))
    first, second = session.scalars(select(Posting).order_by(Posting.id))
    assert (first.role_category, first.role_category_raw) == ("qa", None)
    assert second.role_category == "other"


def test_a_board_category_hook_is_translated_and_kept_raw(client, session, sources_dir):
    path = write_source(sources_dir)
    path.write_text(path.read_text() + "\ndef parse_board_category(html):\n    return 'Grafika i animacja'\n")
    _push(client, A, page("Java Developer", "ACME"))
    posting = session.scalar(select(Posting))
    assert (posting.role_category, posting.role_category_raw) == ("creative", "Grafika i animacja")


def test_duplicate_check_uses_the_source_company_index(session):
    """Not the source index alone: that walks every stored page of the source (minutes per
    pushed page on a Raspberry Pi once a board has thousands of postings)."""
    query = same_company_offers("justjoin", "acme").compile(session.get_bind(), compile_kwargs={"literal_binds": True})
    plan = " ".join(row[-1] for row in session.execute(text(f"EXPLAIN QUERY PLAN {query}")))
    assert "ix_postings_source_company (source_key=? AND company_key=?)" in plan
