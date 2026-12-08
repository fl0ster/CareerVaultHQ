"""CareerVaultHQ scraper: scrapes job boards on a schedule and pushes the raw job pages to
the job repository (``/v1/ingest``, with its ingest token), which parses and serves them.

Runs as one process (FastAPI for its config page + an asyncio scheduler, SQLite for its
sources and runs). It never imports the app; it shares the source modules
(``careervault_jobsources``) with the repository.
"""

__version__ = "0.1.0"
