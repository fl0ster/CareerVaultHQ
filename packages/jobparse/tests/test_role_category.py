import pytest

from careervault_jobparse.text.role_category import (
    LABELS,
    OTHER,
    ROLE_CATEGORIES,
    board_category_from_jobposting,
    role_category_for,
    role_category_from_text,
)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Senior Backend Developer (Java)", "engineering"),
        ("Frontend Developer React", "engineering"),
        ("UI Developer", "engineering"),
        ("Graphics Programmer", "engineering"),
        ("Gameplay Programmer (Unity)", "engineering"),
        ("Programista PHP", "engineering"),
        ("Inżynier oprogramowania C++", "engineering"),
        ("Tech Lead", "engineering"),
        ("Java Dev", "engineering"),
        ("Data Engineer", "data"),
        ("Data Platform Engineer", "data"),
        ("Machine Learning Engineer", "data"),
        ("Analityk danych", "data"),
        ("DevOps Engineer", "infrastructure"),
        ("Site Reliability Engineer", "infrastructure"),
        ("Administrator systemów Linux", "infrastructure"),
        ("Penetration Tester", "infrastructure"),
        ("Cyber Security Analyst", "infrastructure"),
        ("QA Engineer", "qa"),
        ("Test Automation Developer", "qa"),
        ("Junior Game Tester", "qa"),
        ("Tester oprogramowania", "qa"),
        ("UX/UI Designer", "design"),
        ("Level Designer", "design"),
        ("Product Designer", "design"),
        ("Projektant wnętrz", "design"),
        ("Sound Designer", "creative"),
        ("Cinematic Designer", "creative"),
        ("Graphic Designer", "creative"),
        ("Concept Artist", "creative"),
        ("3D Animator", "creative"),
        ("Grafik 2D", "creative"),
        ("Product Manager", "management"),
        ("Engineering Manager", "management"),
        ("Producer", "management"),
        ("Kierownik projektu", "management"),
        ("Business Analyst", "management"),
        ("Scrum Master", "management"),
        ("Marketing Manager", "marketing"),
        ("SEO Specialist", "marketing"),
        ("Copywriter", "marketing"),
        ("Account Manager", "sales"),
        ("Business Development Representative", "sales"),
        ("Sales Engineer", "sales"),
        ("Przedstawiciel handlowy", "sales"),
        ("Customer Success Manager", "support"),
        ("Konsultant ds. obsługi klienta", "support"),
        ("IT Support Specialist", "support"),
        ("HR Business Partner", "hr"),
        ("Specjalista ds. rekrutacji", "hr"),
        ("Księgowa", "finance"),
        ("Financial Controller", "finance"),
        ("Office Manager", "operations"),
        ("Specjalista ds. logistyki", "operations"),
        ("Radca prawny", "operations"),
        ("Ślusarz", None),
        ("", None),
        (None, None),
    ],
)
def test_role_category_from_title(title, expected):
    assert role_category_from_text(title) == expected


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        # skillshot.pl
        ("Programowanie", "engineering"),
        ("Grafika i animacja", "creative"),
        ("Design", "design"),
        ("Audio", "creative"),
        ("Testowanie", "qa"),
        ("Zarządzanie", "management"),
        ("Inne", None),
        # labels other boards use
        ("IT - Rozwój oprogramowania", "engineering"),
        ("Backend", "engineering"),
        ("Business Intelligence", "data"),
        ("Obsługa klienta", "support"),
        ("Finanse / Ekonomia", "finance"),
        ("Human Resources", "hr"),
        ("Sprzedaż", "sales"),
    ],
)
def test_role_category_from_board_label(label, expected):
    assert role_category_from_text(label) == expected


def test_role_category_for_prefers_the_board_label_then_the_title():
    assert role_category_for("Testowanie", "Senior Java Developer") == "qa"
    assert role_category_for("Inne", "Senior Java Developer") == "engineering"
    assert role_category_for(None, "Senior Java Developer") == "engineering"


def test_role_category_for_always_returns_a_category():
    assert role_category_for("Inne", "Ślusarz") == OTHER
    assert role_category_for(None, None) == OTHER


def test_role_category_for_aliases_win_and_are_normalised():
    aliases = {"Kreatywne": "creative", "Projekty": "management", "Zepsute": "nonsense"}
    assert role_category_for("  KREATYWNE ", "Java Developer", aliases) == "creative"
    assert role_category_for("Projekty", "QA Engineer", aliases) == "management"
    # An alias to an unknown category is ignored: the rules translate the label instead.
    assert role_category_for("Zepsute", "QA Engineer", aliases) == "qa"


def test_every_category_has_a_label():
    assert set(LABELS) == set(ROLE_CATEGORIES)


def test_board_category_from_jobposting():
    assert board_category_from_jobposting({"occupationalCategory": " Software Development "}) == "Software Development"
    assert board_category_from_jobposting({"occupationalCategory": ["IT", {"name": "Backend"}]}) == "IT, Backend"
    assert board_category_from_jobposting({"industry": "Gaming"}) == "Gaming"
    assert board_category_from_jobposting({}) == ""
    assert board_category_from_jobposting(None) == ""
