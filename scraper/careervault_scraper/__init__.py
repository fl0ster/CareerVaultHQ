"""CareerVaultHQ scraper: scrapes job boards, parses and deduplicates the postings,
resolves their companies and serves them as a cursor-paged feed over HTTP (``/v1``).

Runs as one process (FastAPI + an asyncio scheduler, SQLite storage), bundled next to the
app on a Raspberry Pi or deployed as a managed service. It never imports the app; both
share only ``careervault_jobparse``.
"""

__version__ = "0.1.0"
