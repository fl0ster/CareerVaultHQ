"""Pica job repository: ingests the raw job pages the scraper pushes, parses,
deduplicates and catalogues them (sources, companies), enriches them on demand and serves
them as a cursor-paged feed over HTTP (``/v1``).

One process (FastAPI, SQLite storage). It never imports the app; both share only
``pica_jobparse``, and it shares the source modules (``pica_jobsources``)
with the scraper.
"""

__version__ = "0.1.0"
