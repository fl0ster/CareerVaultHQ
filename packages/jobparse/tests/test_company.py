import pytest

from careervault_jobparse.text.company import normalize_company_name, similarity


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
