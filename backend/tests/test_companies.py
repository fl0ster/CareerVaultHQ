"""Companies by deterministic id (``app.services.companies``): the id is ``company_key`` of
the name, the same one every scraper assigns."""

from sqlalchemy import func, select

from app import models
from app.integrations.scraper.models import CompanyRef
from app.services.companies import company_for, find_company, resolve_career_companies, upsert_feed_company


def _count(session):
    return session.scalar(select(func.count()).select_from(models.Company))


def test_company_for_gets_or_creates_by_key(db_session):
    techland = company_for(db_session, "Techland Sp. z o.o.")
    assert (techland.id, techland.name) == ("techland", "Techland Sp. z o.o.")
    assert company_for(db_session, "TECHLAND S.A.") is techland  # same id, first name kept
    assert company_for(db_session, "Techlnad").id == "techlnad"  # a typo is another company
    assert company_for(db_session, "  ") is None
    assert _count(db_session) == 2


def test_feed_company_lands_on_the_same_row_as_a_local_name(db_session):
    local = company_for(db_session, "ACME Corp")
    local.tag = "avoid"
    feed = upsert_feed_company(db_session, CompanyRef(id="acme", name="Acme Corporation"))
    assert feed is local and feed.tag == "avoid" and feed.name == "ACME Corp"
    assert upsert_feed_company(db_session, CompanyRef(id="globex", name="Globex")).name == "Globex"


def test_find_company_is_read_only(db_session):
    acme = company_for(db_session, "ACME")
    assert find_company(db_session, "Acme Inc.") is acme
    assert find_company(db_session, "Nowhere") is None
    assert find_company(db_session, None) is None
    assert _count(db_session) == 1


def test_resolve_career_companies(db_session):
    class Entry:
        def __init__(self, id, kind, employer):
            self.id, self.kind, self.employer = id, kind, employer

    job = models.WorkHistoryEntry.KIND_JOB
    matched = resolve_career_companies(
        db_session,
        [Entry(1, job, "Acme Corp"), Entry(2, job, "ACME corp."), Entry(3, "education", "MIT"), Entry(4, job, "")],
    )
    assert {k: c.id for k, c in matched.items()} == {1: "acme", 2: "acme"}
    assert _count(db_session) == 1
