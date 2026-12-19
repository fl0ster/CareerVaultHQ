import pytest

from app.services.job_location import parsed_location


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Location: Warszawa", ("Warszawa", "")),
        ("Location: Warsaw, Poland", ("Warsaw", "Poland")),
        ("Location: Poland", ("", "Poland")),
        ("Lokalizacja: Kraków", ("Kraków", "")),
        ("Location: Warszawa, Warszawa", ("Warszawa", "")),
        ("Location: Krucza 50, Śródmieście, Warszawa", ("Krucza 50, Śródmieście, Warszawa", "")),
        ("Location: Warsaw, Krakow", ("Warsaw, Krakow", "")),
        ("Location: Remote", None),
        ("Location: Remote, Gdańsk", ("Gdańsk", "")),
        # schema.org job postings
        ("Location: Berlin, Germany; Paris, France", ("Berlin, Germany; Paris, France", "")),
        ("Location: Berlin, Germany; applicants from: Germany; TELECOMMUTE", ("Berlin", "Germany")),
        ("Location: applicants from: Poland; TELECOMMUTE", None),
        ("Location: " + "you can work from many places " * 10, None),
        ("Location:", None),
        ("We have a great location: the centre", None),
    ],
)
def test_parsed_location(line, expected):
    assert parsed_location(f"Title: Dev\n{line}\nDescription:\nA job.") == expected


def test_no_description():
    assert parsed_location(None) is None
