import pytest

from careervault_jobparse.text.salary import salary_from_jobposting, salary_from_text


def _bounds(text, **kw):
    s = salary_from_text(text, **kw)
    return s and (s["min"], s["max"], s["currency"], s["period"], s["gross"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Wynagrodzenie: 15 000 - 20 000 PLN brutto/mies.", (15000, 20000, "PLN", "month", True)),
        ("B2B: 120-150 zł/h netto + VAT", (120, 150, "PLN", "hour", False)),
        ("Salary starting from 6,5k PLN (net)", (6500, None, "PLN", None, False)),
        ("Up to 90 000 EUR per year gross", (None, 90000, "EUR", "year", True)),
        ("Salary: 10-15k USD monthly", (10000, 15000, "USD", "month", None)),
        ("Stawka 12.000,00 zł", (12000, 12000, "PLN", None, None)),
        ("wynagrodzenie rzędu 6 000 na rękę", (6000, 6000, None, None, False)),
    ],
)
def test_salary_from_text(text, expected):
    assert _bounds(text) == expected


def test_salary_from_text_skips_non_salaries():
    assert salary_from_text("At least 2 years of experience\n.NET 8, 100% remote") is None
    assert salary_from_text("") is None


def test_salary_from_text_prefers_salary_line_and_keeps_raw():
    s = salary_from_text("Benefits worth 500 PLN\nWe pay 20 000 PLN gross")
    assert (s["min"], s["raw"]) == (20000, "We pay 20 000 PLN gross")


def test_dotnet_is_not_net_salary():
    assert salary_from_text(".NET developer, salary 20 000 PLN")["gross"] is None


def test_default_currency():
    assert salary_from_text("wynagrodzenie 8 000", default_currency="PLN")["currency"] == "PLN"


def test_salary_from_jobposting():
    ld = {"baseSalary": {"currency": "pln", "value": {"minValue": 100, "maxValue": 140, "unitText": "HOUR"}}}
    s = salary_from_jobposting(ld)
    assert (s["min"], s["max"], s["currency"], s["period"]) == (100, 140, "PLN", "hour")
    assert salary_from_jobposting({}) is None
