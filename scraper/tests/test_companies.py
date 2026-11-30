from sqlalchemy import func, select

from careervault_scraper import companies
from careervault_scraper.companies import resolve_company
from careervault_scraper.store import Company, CompanyAlias, CompanyChange


def test_new_exact_alias_and_fuzzy(session):
    new = resolve_company(session, "Techland Sp. z o.o.", source_key="skillshot")
    assert new.created and new.match_kind == CompanyAlias.MATCH_NEW
    assert new.company.name == "Techland Sp. z o.o."

    again = resolve_company(session, "Techland Sp. z o.o.")
    assert again.match_kind == companies.MATCH_ALIAS and again.company.id == new.company.id

    exact = resolve_company(session, "TECHLAND SP Z O O")
    assert exact.match_kind == companies.MATCH_ALIAS  # same normalised spelling

    typo = resolve_company(session, "Techlnad Sp. z o.o.")
    assert typo.match_kind == CompanyAlias.MATCH_FUZZY and typo.company.id == new.company.id
    assert typo.similarity >= companies.FUZZY_THRESHOLD

    other = resolve_company(session, "People Can Fly")
    assert other.created
    session.commit()
    assert session.scalar(select(func.count()).select_from(Company)) == 2


def test_empty_name_resolves_to_nothing(session):
    assert resolve_company(session, "  ") is None
    assert resolve_company(session, None) is None


def test_every_new_spelling_is_a_change(session):
    resolve_company(session, "Techland")
    resolve_company(session, "Techland")  # known alias: no change
    resolve_company(session, "Techlandd")  # fuzzy alias: change
    session.commit()
    assert session.scalar(select(func.count()).select_from(CompanyChange)) == 2
