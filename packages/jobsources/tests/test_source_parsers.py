"""Source-specific salary / work-mode hooks (``generic`` JSON-LD fallback and ``skillshot``)."""

import pytest

from careervault_jobsources import generic
from careervault_jobsources.parse import parse_page
from careervault_jobsources.sources import skillshot


def test_generic_parse_salary_reads_jsonld_then_text():
    page = (
        '<html><script type="application/ld+json">{"@type": "JobPosting", "title": "Dev", '
        '"baseSalary": {"currency": "EUR", "value": {"value": 5000, "unitText": "MONTH"}}}</script></html>'
    )
    assert generic.parse_salary(page)["max"] == 5000
    text_page = "<html><body><main><p>" + "x " * 120 + "</p><p>Salary: 7 000 PLN</p></main></body></html>"
    assert generic.parse_salary(text_page)["min"] == 7000


def test_skillshot_parse_salary():
    html = (
        "<html><body><nav>Premium 99 zł</nav><div id='job_presentation'><h1>Dev</h1>"
        "<ul><li>Employment contract</li><li>wynagrodzenie na okresie próbnym rzędu 6 000 na rękę</li></ul>"
        "</div></body></html>"
    )
    s = skillshot.parse_salary(html)
    assert (s["min"], s["max"], s["currency"], s["gross"]) == (6000, 6000, "PLN", False)
    assert skillshot.parse_salary("<html><body><div id='job_presentation'>No pay info</div></body></html>") is None


def test_generic_parse_work_mode_reads_jsonld_then_text():
    page = (
        '<html><head><script type="application/ld+json">'
        '{"@type": "JobPosting", "title": "Dev", "jobLocationType": "TELECOMMUTE"}'
        "</script></head><body></body></html>"
    )
    assert generic.parse_work_mode(page) == "remote"
    text_page = "<html><body><main><p>" + "x " * 120 + "</p><p>Hybrid work in Berlin</p></main></body></html>"
    assert generic.parse_work_mode(text_page) == "hybrid"


def _skillshot_page(location: str, body: str = "<p>We need a dev</p>") -> str:
    return (
        "<html><body><nav>Praca zdalna - wszystkie oferty</nav><div id='job_presentation'><h1>Dev</h1>"
        "<p><span style='color: #777;'>dla</span> <b><a href='/users/7'>ACME</a> <img src='x.svg' /></b>"
        f" <span style='color: #777;'>w</span> {location}\n  </p>"
        f"<div>{body}</div></div></body></html>"
    )


def test_skillshot_parse_location():
    assert skillshot.parse_location(_skillshot_page("Warszawa / Zdalnie")) == "Warszawa / Zdalnie"
    assert skillshot.parse_location("<html><body><div id='job_presentation'><h1>Dev</h1></div></body></html>") == ""


@pytest.mark.parametrize(
    ("location", "body", "expected"),
    [
        ("Warszawa / Zdalnie", "", "remote"),
        ("remote", "", "remote"),
        ("Warszawa (model hybrydowy)", "", "hybrid"),
        ("Katowice / praca zdalna / system hybrydowy", "", "hybrid"),
        ("ON-SITE in Poznań", "", "office"),
        ("Łódź", "<ul><li>Pracy stacjonarnej w biurze</li></ul>", "office"),
        ("Gdańsk", "<p>Hybrid: 3 days in the office</p>", "hybrid"),
        ("Łódź", "<p>We need a dev</p>", None),
    ],
)
def test_skillshot_parse_work_mode(location, body, expected):
    assert skillshot.parse_work_mode(_skillshot_page(location, body)) == expected


def test_skillshot_parse_work_mode_ignores_page_chrome():
    """Page chrome ("Praca zdalna" in the nav) does not count; without a location there is no mode."""
    html = "<html><body><nav>Praca zdalna</nav><div id='job_presentation'><h1>Dev</h1></div></body></html>"
    assert skillshot.parse_work_mode(html) is None


def _badge_page(category: str | None, title: str = "Dev") -> str:
    badge = f"<span class='badge badge-job-category'>{category}</span>" if category else ""
    return (
        f"<html><body><div id='job_presentation'><h1>{title}</h1>"
        f"<p><span class='badge badge-job-stala'>Praca stała</span> {badge}</p></div></body></html>"
    )


def test_skillshot_parse_board_category():
    assert skillshot.parse_board_category(_badge_page("Grafika i animacja")) == "Grafika i animacja"
    assert skillshot.parse_board_category(_badge_page(None)) == ""


@pytest.mark.parametrize(
    ("category", "title", "expected"),
    [
        ("Programowanie", "Junior Unity Developer", "engineering"),
        ("Grafika i animacja", "3D Artist", "creative"),
        ("Design", "Level Designer", "design"),
        ("Audio", "Sound Designer", "creative"),
        ("Testowanie", "Junior Game Tester", "qa"),
        ("Zarządzanie", "Producer", "management"),
        ("Testowanie", "Senior Java Developer", "qa"),  # the board's label beats the title
        ("Inne", "Cinematic Designer", "creative"),  # "Inne" says nothing: the title decides
        ("Inne", "Ślusarz", "other"),
        (None, "QA Engineer", "qa"),
    ],
)
def test_skillshot_role_category_is_translated(category, title, expected):
    html = _badge_page(category, title)
    page = parse_page(skillshot, html)
    assert page.role_category == expected
    assert page.role_category_raw == (category or "")


def test_skillshot_fetch_jobs_reads_every_listing_page(monkeypatch):
    def listing(ids):
        return "".join(f"<a href='/jobs/{i}-offer'>Offer</a>" for i in ids)

    pages = {1: listing([1, 2]), 2: listing([3]), 3: listing([])}
    requested = []

    class Response:
        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            pass

    def fake_get(url, params, **kwargs):
        requested.append((url, params["page"]))
        return Response(pages[params["page"]])

    monkeypatch.setattr(skillshot.httpx, "get", fake_get)
    monkeypatch.setattr(skillshot, "LISTING_PAGE_DELAY", 0)
    links = [job["link"] for job in skillshot.fetch_jobs()]
    assert links == [f"https://www.skillshot.pl/jobs/{i}-offer" for i in (1, 2, 3)]
    assert requested == [("https://www.skillshot.pl/jobs", n) for n in (1, 2, 3)]


def test_skillshot_fetch_jobs_stops_at_max_pages(monkeypatch):
    calls = iter(range(1000))

    class Response:
        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            pass

    monkeypatch.setattr(skillshot.httpx, "get", lambda url, params, **kw: Response(f"<a href='/jobs/{next(calls)}'>x</a>"))
    monkeypatch.setattr(skillshot, "LISTING_PAGE_DELAY", 0)
    assert len(skillshot.fetch_jobs()) == skillshot.MAX_PAGES


def test_generic_parse_board_category_reads_jsonld():
    html = (
        "<html><head><script type='application/ld+json'>"
        '{"@type": "JobPosting", "title": "Dev", "occupationalCategory": "Software Development"}'
        "</script></head><body></body></html>"
    )
    assert generic.parse_board_category(html) == "Software Development"
    assert generic.parse_board_category("<html><body>Nothing</body></html>") == ""
