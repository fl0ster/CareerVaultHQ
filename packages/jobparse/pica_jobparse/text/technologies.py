"""Skill names (technologies, tools, methods, standards): one comparison key per skill,
without any skill list. The code says "technology" for any hard skill.

``technology_key`` only applies spelling rules that hold for any skill: case,
spacing and punctuation are ignored, a trailing version number is dropped (but not the
number of a standard: "ISO 9001") and a ``.js`` /
``JS`` suffix is optional. So "React.js", "ReactJS", "react-js" and "React" share a key,
as do "Java 17" and "Java", but spellings that are genuinely different words ("Postgres"
vs "PostgreSQL", "k8s" vs "Kubernetes") stay apart. The extraction prompt asks the model
for each skill's fullest name, which merges most of those on the job side.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_VERSION_SUFFIX = re.compile(r"\s+v?\d+(\.\d+)*(\.x)?\+?$")
"""Trailing version numbers ("Java 17", "Python 3.11", "Angular 15"); a space must precede
the version so names like "S3" or "EC2" are kept."""

_STANDARD = re.compile(r"(iso|iec|en|din|pn|bs|ansi|nfpa)\b")
"""Standards bodies: the number after one is the name itself ("ISO 9001" is not "ISO 27001")."""

_IGNORED = re.compile(r"[^\w+#]")
"""Everything but letters, digits, ``+`` and ``#`` (so "C", "C++" and "C#" stay apart)."""


def technology_key(name: str) -> str:
    """The comparison key of a skill name ("" for a blank name)."""
    name = name.strip().lower()
    if not _STANDARD.match(name):
        name = _VERSION_SUFFIX.sub("", name) or name
    key = _IGNORED.sub("", name).replace("_", "")
    if key.endswith("js") and len(key) > 2:
        key = key[:-2]
    return key


def dedupe_technologies(names: Iterable[str]) -> list[dict[str, str]]:
    """``[{"name": <first spelling seen>, "key": technology_key(name)}, ...]`` with one
    entry per key, in input order."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for name in names:
        clean = " ".join(name.split())
        key = technology_key(clean)
        if key and key not in seen:
            seen.add(key)
            out.append({"name": clean, "key": key})
    return out
