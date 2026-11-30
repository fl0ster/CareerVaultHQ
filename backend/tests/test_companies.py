"""The company mirror (``mirror_company``) and local matching (``find_company``,
``local_company``). Resolution itself lives in the scraper (``scraper/tests``)."""

from sqlalchemy import func, select

from app import models
from app.integrations.scraper.models import CompanyRef, FeedAlias, FeedCompany
from app.services import companies
from app.services.companies import find_company, local_company, mirror_company, mirror_company_ref
from tests.conftest import add_company, ensure_source


def _feed(feed_id, name, *aliases, kind="new", source=None):
    norm = companies.normalize_company_name
    return FeedCompany(
        id=feed_id,
        name=name,
        normalized_name=norm(name),
        aliases=[FeedAlias(alias=a, normalized_alias=norm(a), match_kind=kind, source=source) for a in (name, *aliases)],
    )


def _count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_mirror_creates_company_and_aliases(db_session):
    src = ensure_source(db_session)
    company = mirror_company(db_session, _feed(7, "Techland", "Techland S.A.", source="skillshot"), {"skillshot": src})
    db_session.commit()
    assert (company.feed_id, company.name, company.normalized_name) == (7, "Techland", "techland")
    assert sorted(a.alias for a in company.aliases) == ["Techland", "Techland S.A."]
    assert {a.source.key for a in company.aliases} == {"skillshot"}


def test_mirror_update_keeps_user_fields_and_adds_aliases(db_session):
    company = mirror_company(db_session, _feed(7, "Techland"))
    company.tag, company.notes = "favourite", "great"
    db_session.commit()
    again = mirror_company(db_session, _feed(7, "Techland", "Techlnad"))
    db_session.commit()
    assert again.id == company.id
    assert (again.tag, again.notes) == ("favourite", "great")
    assert sorted(a.alias for a in again.aliases) == ["Techland", "Techlnad"]
    assert _count(db_session, models.Company) == 1


def test_mirror_moves_an_alias_merged_into_another_company(db_session):
    mirror_company(db_session, _feed(1, "Techlnad"))
    techland = mirror_company(db_session, _feed(2, "Techland", "Techlnad"))
    db_session.commit()
    alias = db_session.scalar(select(models.CompanyAlias).where(models.CompanyAlias.normalized_alias == "techlnad"))
    assert alias.company_id == techland.id
    assert _count(db_session, models.CompanyAlias) == 2


def test_mirror_relinks_a_local_company_by_name(db_session):
    """A company created locally (career employer) or under a previous scraper is adopted."""
    local = local_company(db_session, "ACME Corp")
    local.tag = "avoid"
    db_session.commit()
    assert local.feed_id is None
    adopted = mirror_company(db_session, _feed(42, "ACME Corp"))
    assert (adopted.id, adopted.feed_id, adopted.tag) == (local.id, 42, "avoid")
    assert mirror_company_ref(db_session, CompanyRef(id=42, name="ACME Corp")).id == local.id


def test_find_company_by_alias_exact_and_fuzzy(db_session):
    techland = add_company(db_session, "Techland", "Techland Sp. z o.o.")
    add_company(db_session, "People Can Fly")
    db_session.commit()
    assert find_company(db_session, "TECHLAND SP Z O O") == techland  # alias
    assert find_company(db_session, "techland") == techland  # exact
    assert find_company(db_session, "Techlnad") == techland  # fuzzy
    assert find_company(db_session, "Nobody") is None
    assert find_company(db_session, "  ") is None
    assert find_company(db_session, "Techlnad", threshold=0.99) is None


def test_short_names_are_never_fuzzy_matched(db_session):
    add_company(db_session, "EA")
    db_session.commit()
    assert find_company(db_session, "EB") is None


def test_find_company_never_writes(db_session):
    find_company(db_session, "Brand New Co")
    db_session.commit()
    assert _count(db_session, models.Company) == 0


def test_local_company_reuses_a_match_or_creates_one(db_session):
    acme = add_company(db_session, "ACME")
    assert local_company(db_session, "acme") == acme
    new = local_company(db_session, "Nowhere Ltd")
    assert new.feed_id is None and [a.alias for a in new.aliases] == ["Nowhere Ltd"]
    assert local_company(db_session, "  ") is None
