"""Company names: normalisation, similarity and the deterministic company id (``company_key``).

>>> normalize_company_name("  Techland Sp. z o.o. ")
'techland sp z o o'
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_company_name(raw: str) -> str:
    """Deterministic lookup key: accents stripped, casefolded, anything that is not a
    letter or digit collapsed to a single space.

    >>> normalize_company_name("  Techland Sp. z o.o. ")
    'techland sp z o o'
    """
    text = unicodedata.normalize("NFKD", raw)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("ł", "l").replace("Ł", "L").casefold()
    return _NON_ALNUM_RE.sub(" ", text).strip()


def similarity(a: str, b: str) -> float:
    """Similarity (0-1) between two normalised names."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


COMPANY_KEY_VERSION = 1
"""Version of ``company_key``. Company ids are ``company_key`` values, shared by every
scraper and the app, so any change to the function or to ``LEGAL_SUFFIXES`` changes ids:
it is a breaking contract change and must bump this number."""

LEGAL_SUFFIXES: tuple[tuple[str, ...], ...] = tuple(
    tuple(suffix.split())
    for suffix in (
        # Polish
        "spolka z ograniczona odpowiedzialnoscia",
        "spolka akcyjna",
        "spolka komandytowa",
        "spolka jawna",
        "sp z o o",
        "sp zoo",
        "sp k",
        "sp j",
        "s a",
        "sa",
        # English
        "corporation",
        "limited",
        "corp",
        "ltd",
        "inc",
        "llc",
        "plc",
        "co",
        # Other European
        "gmbh",
        "kg",
        "s r o",
        "sarl",
        "sas",
        "srl",
        "aps",
        "ag",
        "bv",
        "nv",
        "oy",
        "ab",
        "as",
    )
)
"""Trailing legal-form words dropped by ``company_key`` (normalised spellings)."""


def company_key(raw: str | None) -> str | None:
    """Deterministic company id: the normalised name without trailing legal-form words,
    words joined with ``-``. Any two scrapers (and the app) derive the same id from the same
    name without coordinating; spellings that differ beyond case, punctuation, accents and
    legal form (typos, abbreviations) are different companies. ``None`` for an empty name.

    >>> company_key("CD PROJEKT RED S.A.")
    'cd-projekt-red'
    >>> company_key("Techland Sp. z o.o.")
    'techland'
    """
    words = normalize_company_name(raw or "").split()
    if not words:
        return None
    stripped = words
    changed = True
    while changed:
        changed = False
        for suffix in LEGAL_SUFFIXES:
            if len(stripped) > len(suffix) and tuple(stripped[-len(suffix) :]) == suffix:
                stripped = stripped[: -len(suffix)]
                changed = True
                break
    return "-".join(stripped)
