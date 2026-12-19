"""Where a job is, read from its description: the job boards' parsers (and the JSON-LD fallback)
write it there as a "Location: ..." line (``pica_jobsources``)."""

from __future__ import annotations

import re

from app.services.career import split_location
from app.services.countries import split_country

_LINE = re.compile(r"(?im)^[ \t]*(?:location|lokalizacja):[ \t]*(\S.*)$")
_NOT_A_PLACE = re.compile(r"(?i)applicants from:.*|telecommute")
"""What ``pica_jobsources`` adds to the places of a schema.org ``JobPosting``."""
MAX_CHARS = 256
"""A longer line is prose, not a place."""


def parsed_location(description: str | None) -> tuple[str, str] | None:
    """``(city, country)`` of the job, either maybe blank; ``None`` when its description states no
    place. The city is the text as the board wrote it, so it may hold a street or several cities,
    without repeats and without how far the work is remote (that is the job's work mode)."""
    match = _LINE.search(description or "")
    if match is None or len(match[1]) > MAX_CHARS:
        return None
    places = []
    for text in match[1].split(";"):
        if _NOT_A_PLACE.fullmatch(text.strip()):
            continue
        place = split_location(text.strip())[1] or ""
        parts = dict.fromkeys(part.strip() for part in place.split(",") if part.strip())
        if parts:
            places.append(", ".join(parts))
    if len(places) == 1:
        city, country = split_country(places[0])
        return city or "", country or ""
    # Each of several places keeps its own country.
    return ("; ".join(dict.fromkeys(places)), "") if places else None
