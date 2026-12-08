from sqlalchemy import func, select

from careervault_job_repository.companies import company_for
from careervault_job_repository.store import Company


def test_company_for_gets_or_creates_by_key(session):
    first = company_for(session, "Techland Sp. z o.o.")
    assert (first.key, first.name) == ("techland", "Techland Sp. z o.o.")
    assert company_for(session, "TECHLAND S.A.") is first  # same key, first spelling kept
    other = company_for(session, "Techlnad")  # typos are other companies
    assert other.key == "techlnad"
    session.commit()
    assert session.scalar(select(func.count()).select_from(Company)) == 2


def test_empty_name_is_no_company(session):
    assert company_for(session, "  ") is None
    assert company_for(session, None) is None
