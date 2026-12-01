import pytest

from careervault_jobparse.text.work_mode import work_mode_from_jobposting, work_mode_from_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("zdalnie", "remote"),
        ("Polska / zdalnie", "remote"),
        ("100% remote", "remote"),
        ("Work from home, flexible hours", "remote"),
        ("Warszawa (model hybrydowy)", "hybrid"),
        ("Hybrid: 2 days a week in the office", "hybrid"),
        ("Wrocław / Hybrydowo / Zdalnie", "hybrid"),
        ("Remote or on-site in Kraków", "hybrid"),
        ("ON-SITE in Poznań", "office"),
        ("Szczecin - Stacjonarnie", "office"),
        ("Pracy stacjonarnej w biurze w centrum Łodzi", "office"),
        ("Full-time, in our office in Gdańsk. No remote work.", "office"),
        ("Brak możliwości pracy zdalnej, praca w biurze", "office"),
        ("Warszawa", None),
        ("Darmowe lokale biurowe, owocowe czwartki", None),
        ("", None),
        (None, None),
    ],
)
def test_work_mode_from_text(text, expected):
    assert work_mode_from_text(text) == expected


def test_work_mode_from_jobposting():
    assert work_mode_from_jobposting({"jobLocationType": "TELECOMMUTE"}) == "remote"
    assert work_mode_from_jobposting({"jobLocationType": ["TELECOMMUTE"]}) == "remote"
    assert work_mode_from_jobposting({"jobLocation": {"address": "Berlin"}}) is None
    assert work_mode_from_jobposting(None) is None
