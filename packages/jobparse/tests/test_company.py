import pytest

from careervault_jobparse.text.company import company_key, normalize_company_name, similarity


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Techland Sp. z o.o. ", "techland sp z o o"),
        ("TECHLAND", "techland"),
        ("CD PROJEKT RED S.A.", "cd projekt red s a"),
        ("Flying Wild Hog, Ltd.", "flying wild hog ltd"),
        ("Spółka Przykładowa", "spolka przykladowa"),
        ("Game-Dev & Co", "game dev co"),
        ("", ""),
        ("   ", ""),
    ],
)
def test_normalize_company_name(raw, expected):
    assert normalize_company_name(raw) == expected


def test_similarity_is_bounded():
    assert similarity("techland", "techland") == 1.0
    assert 0.85 <= similarity("techland", "techlnad") < 1.0
    assert similarity("techland", "") == 0.0
    assert similarity("techland", "people can fly") < 0.5


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("Techland", "techland"),
        ("Techland Sp. z o.o.", "techland"),
        ("TECHLAND S.A.", "techland"),
        ("techland sp. z o. o.", "techland"),
        ("CD PROJEKT RED S.A.", "cd-projekt-red"),
        ("CD Projekt", "cd-projekt"),
        ("Spółka Przykładowa", "spolka-przykladowa"),
        ("Acme, Inc.", "acme"),
        ("Acme Holding GmbH & Co. KG", "acme-holding"),
        ("Globex Corp Ltd", "globex"),
        ("S.A.", "s-a"),
        ("Inc", "inc"),
        ("", None),
        ("  ", None),
        (None, None),
    ],
)
def test_company_key(raw, key):
    assert company_key(raw) == key


def test_company_key_is_idempotent_on_its_words():
    for raw in ("CD PROJEKT RED S.A.", "Techland Sp. z o.o.", "Globex Corp Ltd"):
        key = company_key(raw)
        assert company_key(key.replace("-", " ")) == key
