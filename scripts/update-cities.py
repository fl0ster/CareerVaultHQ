"""Rebuilds frontend/src/places/cities.txt, the cities the location picker offers, from GeoNames.

    curl -O https://download.geonames.org/export/dump/cities15000.zip
    python scripts/update-cities.py cities15000.zip

One "CC<tab>name" line per city of over 15,000 people, the largest first.
Data: GeoNames (https://www.geonames.org), CC BY 4.0.
"""

import io
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).parent.parent / "frontend/src/places/cities.txt"
# Districts of a city, and places that are no more.
SKIPPED = {"PPLX", "PPLH", "PPLQ", "PPLW", "PPLCH"}

with zipfile.ZipFile(sys.argv[1]) as archive:
    text = io.TextIOWrapper(archive.open("cities15000.txt"), encoding="utf-8")
    rows = [line.rstrip("\n").split("\t") for line in text]
rows = [row for row in rows if row[7] not in SKIPPED]
rows.sort(key=lambda row: (-int(row[14]), row[1]))
# A name held by several cities of a country is listed once.
cities = dict.fromkeys(f"{row[8]}\t{row[1]}" for row in rows)
OUT.write_text("\n".join(cities) + "\n", encoding="utf-8")
print(f"{len(cities)} cities")
