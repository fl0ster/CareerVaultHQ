"""Polish job-board sources (justjoin, nofluffjobs, bulldogjob, theprotocol, pracuj_it,
thesmartjobs): listing parsing and job-page hooks, on small hand-made fixtures trimmed from
what the live pages serve."""

import json

import pytest

from careervault_jobsources.sources import bulldogjob, justjoin, nofluffjobs, pracuj_it, theprotocol

EMPTY = "<html><body><h1>Not found</h1></body></html>"


def _rsc_page(payload: str) -> str:
    """A Next.js page pushing ``payload`` as one RSC chunk."""
    return f"<html><body><script>self.__next_f.push([1,{json.dumps(payload)}])</script></body></html>"


def _script_page(script_id: str, data: dict) -> str:
    return f'<html><body><script id="{script_id}" type="application/json">{json.dumps(data)}</script></body></html>'


def _next_page(page_props: dict) -> str:
    return _script_page("__NEXT_DATA__", {"props": {"pageProps": page_props}})


ALL = (justjoin, nofluffjobs, bulldogjob, theprotocol, pracuj_it)


@pytest.mark.parametrize("module", ALL, ids=lambda m: m.__name__.rsplit(".", 1)[-1])
def test_hooks_return_empty_on_unrelated_page(module):
    for hook in ("parse_title", "parse_company", "parse_description"):
        assert getattr(module, hook)(EMPTY) == ""
    assert module.parse_salary(EMPTY) is None
    assert module.parse_work_mode(EMPTY) is None


# --- justjoin ---------------------------------------------------------------------------

_JJ_BODY = "<p>We build <strong>apps</strong>.</p><ul><li>Kotlin</li></ul>"
_JJ_OFFER = {
    "offer": {
        "slug": "acme-android-dev-warszawa-mobile",
        "title": "Android Developer",
        "companyName": "Acme",
        "experienceLevel": {"label": "senior", "value": "senior"},
        "workplaceType": {"label": "remote", "value": "remote"},
        "workingTime": {"label": "full_time", "value": "full_time"},
        "city": "Warszawa",
        "street": "remote",
        "employmentTypes": [
            {
                "currency": "EUR",
                "from": 4000.5,
                "to": 5000.5,
                "gross": False,
                "type": "b2b",
                "unit": "month",
                "currencySource": "conversion",
            },
            {
                "currency": "PLN",
                "from": 18000,
                "to": 22000,
                "gross": False,
                "type": "b2b",
                "unit": "month",
                "label": "b2b",
                "currencySource": "original",
            },
        ],  # fmt: skip
        "requiredSkills": [{"name": "Kotlin", "level": 4}],
        "niceToHaveSkills": [{"name": "Compose", "level": 2}],
        "body": "$b4",
    }
}
JJ_PAGE = _rsc_page(f"5:{json.dumps(_JJ_OFFER)}\nb4:T{len(_JJ_BODY.encode()):x},{_JJ_BODY}")


def test_justjoin_parse_jobs():
    page = _rsc_page('3:{"offers":[{"slug":"a-mobile","title":"A"},{"title":"no slug"},{"slug":"b-mobile"}]}')
    assert justjoin.parse_jobs(page) == [
        {"link": "https://justjoin.it/job-offer/a-mobile"},
        {"link": "https://justjoin.it/job-offer/b-mobile"},
    ]
    assert justjoin.parse_jobs(EMPTY) == []


# --- nofluffjobs -------------------------------------------------------------------------

_NFJ_POSTING = {
    "title": "iOS Developer",
    "company": {"name": "Lufthansa Systems Poland"},
    "basics": {"seniority": ["Senior"]},
    "location": {"places": [{"city": "Gdańsk"}], "remote": 3},
    "essentials": {
        "originalSalary": {"currency": "PLN", "types": {"permanent": {"period": "Month", "range": [12000, 22000]}}}
    },
    "requirements": {"musts": [{"value": "Swift"}], "nices": [{"value": "Scrum"}], "description": "<p>2+ years</p>"},
    "specs": {"dailyTasks": ["Build apps"]},
    "details": {"description": "<p>About the <b>project</b></p>"},
    "benefits": {"benefits": ["Sport subscription"], "officePerks": []},
}
NFJ_PAGE = _script_page(
    "serverApp-state",
    {"USER_COUNTRY": "PL", "/posting/ios-developer?salaryCurrency=original&region=pl": _NFJ_POSTING},
)


def test_nofluffjobs_parse_jobs():
    data = {"postings": [{"url": "ios-dev-acme-gdansk", "title": "iOS Dev"}, {"url": "no-title"}], "totalPages": 1}
    assert nofluffjobs.parse_jobs(data) == [{"link": "https://nofluffjobs.com/job/ios-dev-acme-gdansk"}]
    assert "mobile" in nofluffjobs.CATEGORIES and "fullstack" in nofluffjobs.CATEGORIES


def test_nofluffjobs_job_page():
    assert nofluffjobs.parse_title(NFJ_PAGE) == "iOS Developer"
    assert nofluffjobs.parse_company(NFJ_PAGE) == "Lufthansa Systems Poland"
    desc = nofluffjobs.parse_description(NFJ_PAGE)
    for text in ("Salary: permanent: 12000-22000 PLN / Month", "Requirements (Must): Swift", "- Build apps", "project"):
        assert text in desc
    salary = nofluffjobs.parse_salary(NFJ_PAGE)
    assert (salary["min"], salary["max"], salary["currency"], salary["period"], salary["gross"]) == (
        12000,
        22000,
        "PLN",
        "month",
        True,
    )
    assert nofluffjobs.parse_work_mode(NFJ_PAGE) == "hybrid"


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ({"places": [{"city": "Remote"}, {"city": "Warsaw"}], "remote": 5}, "remote"),
        ({"places": [{"city": "Warsaw"}], "remote": 5}, "remote"),
        ({"places": [{"city": "Warsaw"}], "remote": 0}, "office"),
        ({"places": [{"city": "Warsaw"}]}, None),
    ],
)
def test_nofluffjobs_work_mode(location, expected):
    page = _script_page("serverApp-state", {"/posting/x": {**_NFJ_POSTING, "location": location}})
    assert nofluffjobs.parse_work_mode(page) == expected


# --- bulldogjob --------------------------------------------------------------------------

_BD_JOB = {
    "position": "Fullstack Mobile Developer",
    "company": {"name": "TeamQuest"},
    "experienceLevel": "senior",
    "workModes": ["full-remote"],
    "remote": True,
    "locations": [{"location": {"cityEn": "Gdansk", "cityPl": "Gdańsk"}}],
    "employmentType": "full_time",
    "contractB2b": True,
    "b2bSalary": {"currency": "PLN", "hidden": False, "money": "26 000 - 32 000", "timeframe": "month"},
    "contractEmployment": True,
    "employmentSalary": {"currency": "PLN", "hidden": True, "money": "20 000 - 25 000", "timeframe": "month"},
    "technologyTags": ["Kotlin", "Java"],
    "details": "<h2>Co będziesz robić</h2><p>Build mobile apps</p>",
    "requirements": "<ul><li>Kotlin</li></ul>",
    "offer": "<ul><li>Remote work</li></ul>",
}
BD_PAGE = _next_page({"data": {"job": _BD_JOB}})


def test_bulldogjob_parse_jobs():
    page = _next_page({"totalCount": 63, "jobs": [{"id": "268869-senior-dev-xebia"}, {"position": "no id"}]})
    assert bulldogjob.parse_jobs(page) == ([{"link": "https://bulldogjob.pl/companies/jobs/268869-senior-dev-xebia"}], 63)
    assert bulldogjob.parse_jobs(EMPTY) == ([], 0)


def test_bulldogjob_job_page():
    assert bulldogjob.parse_title(BD_PAGE) == "Fullstack Mobile Developer"
    assert bulldogjob.parse_company(BD_PAGE) == "TeamQuest"
    desc = bulldogjob.parse_description(BD_PAGE)
    for text in ("Employment: B2B (26 000 - 32 000 PLN / month), Employment contract", "Build mobile apps", "Remote work"):
        assert text in desc
    salary = bulldogjob.parse_salary(BD_PAGE)
    assert (salary["min"], salary["max"], salary["currency"], salary["period"]) == (26000, 32000, "PLN", "month")
    assert bulldogjob.parse_work_mode(BD_PAGE) == "remote"


def test_bulldogjob_hidden_salary_and_hybrid():
    job = {**_BD_JOB, "contractB2b": False, "workModes": ["hybrid"]}
    page = _next_page({"data": {"job": job}})
    assert bulldogjob.parse_salary(page) is None
    assert bulldogjob.parse_work_mode(page) == "hybrid"


# --- theprotocol -------------------------------------------------------------------------

_TP_OFFER = {
    "attributes": {
        "title": {"value": "Senior Mobile Developer"},
        "employer": {"name": "Ideamotive"},
        "employment": {
            "positionLevelIds": ["senior"],
            "detailedWorkModes": [{"code": "home-office", "name": "praca zdalna"}],
            "typesOfContracts": [
                {
                    "name": "kontrakt B2B",
                    "salary": {
                        "from": 130,
                        "to": 180,
                        "currencyCode": "zł",
                        "timeUnit": {"id": 1, "shortForm": "godz.", "longForm": "godzinowo"},
                        "kindCode": "netto (+ VAT)",
                    },
                }
            ],
        },
    },
    "technologies": {"expected": [{"name": "Swift"}], "optional": [{"name": "Flutter"}]},
    "jsonSections": [
        {"title": "Twój zakres obowiązków", "model": {"modelType": "bullets", "bullets": ["Develop iOS apps"]}}
    ],
}
TP_PAGE = _next_page({"offer": _TP_OFFER})


def test_theprotocol_parse_jobs():
    page = _next_page(
        {"offersResponse": {"page": {"number": 1, "size": 50, "count": 2}, "offers": [{"offerUrlName": "dev,oferta,1"}]}}
    )
    assert theprotocol.parse_jobs(page) == ([{"link": "https://theprotocol.it/szczegoly/praca/dev,oferta,1"}], 2)


def test_theprotocol_job_page():
    assert theprotocol.parse_title(TP_PAGE) == "Senior Mobile Developer"
    assert theprotocol.parse_company(TP_PAGE) == "Ideamotive"
    desc = theprotocol.parse_description(TP_PAGE)
    for text in ("Expected Technologies: Swift", "Twój zakres obowiązków:\n- Develop iOS apps", "kontrakt B2B (130-180"):
        assert text in desc
    salary = theprotocol.parse_salary(TP_PAGE)
    assert (salary["min"], salary["max"], salary["currency"], salary["period"], salary["gross"]) == (
        130,
        180,
        "PLN",
        "hour",
        False,
    )
    assert theprotocol.parse_work_mode(TP_PAGE) == "remote"


def test_theprotocol_several_work_modes_are_hybrid():
    offer = json.loads(json.dumps(_TP_OFFER))
    offer["attributes"]["employment"]["detailedWorkModes"] = [{"code": "home-office"}, {"code": "full-office"}]
    assert theprotocol.parse_work_mode(_next_page({"offer": offer})) == "hybrid"


# --- pracuj_it ---------------------------------------------------------------------------

_PR_OFFER = {
    "attributes": {
        "jobTitle": "Calypso Developer",
        "displayEmployerName": "VISTULO sp. z o.o.",
        "categories": [{"name": "Programming"}],
        "workplaces": [{"displayAddress": "Warszawa"}],
        "employment": {
            "entirelyRemoteWork": False,
            "positionLevels": [{"name": "specialist (Mid / Regular)"}],
            "workModes": [{"code": "hybrid", "name": "hybrid work"}],
            "typesOfContracts": [
                {
                    "name": "B2B contract",
                    "salary": {
                        "from": 220,
                        "to": 250,
                        "currency": {"code": "PLN", "symbol": "zł"},
                        "timeUnit": {"id": 1, "shortForm": {"name": "hr."}, "longForm": {"name": "hourly"}},
                        "salaryKind": {"code": "net-plus-vat", "name": "net (+ VAT)"},
                    },
                }
            ],
        },
    },
    "primaryAttributes": [
        {"label": {"text": "Technologies"}, "model": {"modelType": "open-dictionary", "items": [{"name": "Java"}]}}
    ],
    "sections": [{"title": "Your responsibilities", "model": {"modelType": "bullets", "bullets": ["Build APIs"]}}],
}
PR_PAGE = _next_page(
    {
        "dehydratedState": {
            "queries": [{"state": {"data": None}}, {"state": {"data": _PR_OFFER | {"sections": _PR_OFFER["sections"]}}}]
        }
    }
)


def test_pracuj_parse_jobs():
    listing = {
        "groupedOffersTotalCount": 247,
        "groupedOffers": [
            {"jobTitle": "Dev", "offers": [{"offerAbsoluteUri": "https://www.pracuj.pl/praca/dev,oferta,1"}, {}]},
            {"jobTitle": "No offers", "offers": []},
        ],
    }
    page = _next_page({"dehydratedState": {"queries": [{"state": {"data": listing}}]}})
    assert pracuj_it.parse_jobs(page) == ([{"link": "https://www.pracuj.pl/praca/dev,oferta,1"}], 247)
    assert pracuj_it.parse_jobs(EMPTY) == ([], None)


def test_pracuj_job_page():
    assert pracuj_it.parse_title(PR_PAGE) == "Calypso Developer"
    assert pracuj_it.parse_company(PR_PAGE) == "VISTULO sp. z o.o."
    desc = pracuj_it.parse_description(PR_PAGE)
    for text in ("Contracts: B2B contract (220-250 PLN net (+ VAT) / hourly)", "Technologies:\nJava", "- Build APIs"):
        assert text in desc
    salary = pracuj_it.parse_salary(PR_PAGE)
    assert (salary["min"], salary["max"], salary["currency"], salary["period"], salary["gross"]) == (
        220,
        250,
        "PLN",
        "hour",
        False,
    )
    assert pracuj_it.parse_work_mode(PR_PAGE) == "hybrid"


def test_pracuj_entirely_remote_wins():
    offer = json.loads(json.dumps(_PR_OFFER))
    offer["attributes"]["employment"]["entirelyRemoteWork"] = True
    offer["attributes"]["employment"]["workModes"] = [{"code": "full-office"}, {"code": "home-office"}]
    page = _next_page({"dehydratedState": {"queries": [{"state": {"data": offer}}]}})
    assert pracuj_it.parse_work_mode(page) == "remote"
