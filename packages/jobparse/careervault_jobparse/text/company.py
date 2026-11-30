"""Company-name normalisation and similarity, the building blocks of company resolution.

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
