# careervault-scraper

The CareerVaultHQ job scraper. On a schedule it fetches each job board's listing, asks the job
repository (`../job-repository`) which links are new, fetches those job pages and pushes them
raw to the repository. The repository parses, stores and serves them. Pushing requires the
repository's ingest token, so only the designated scraper can add jobs.

It is one process: FastAPI for its config page plus an asyncio scheduler, on SQLite
(`SCRAPER_DB`, holding only sources and runs). It never imports the app. It shares the source
modules (`../packages/jobsources`) with the repository.

## Run

```sh
pip install -e ../packages/jobparse -e ../packages/jobsources -e ".[dev]"
SCRAPER_DB=sqlite:///./scraper.db SCRAPER_REPOSITORY_URL=http://localhost:8100 SCRAPER_INGEST_TOKEN=dev \
  JOB_SOURCES_DIR=../sources PORT=8101 python -m careervault_scraper   # config page on :8101
pytest && ruff check .
```

To build the Docker image, run this from the repo root: `docker build -f scraper/Dockerfile -t careervaulthq-scraper .`
Mount `/data` for its database and `/sources` for drop-in sources.

## Config page

`http://<host>:8100/` (also `/admin`) is the operator's page. It shows:

- **Sources:** turn scheduled scrapes on or off, set a source's interval (leave it empty for
  the default), "Run now" (this also runs a disabled source), health, and last and next runs.
- **Recent runs:** status, duration, and the listed, new, known and unfetched counts (updated
  while a run is going), plus errors. If the repository is unreachable or rejects the token,
  the run fails and shows the error.
- **Service:** the effective settings. Secrets appear only as "set" or "not set".

It asks for `SCRAPER_ADMIN_TOKEN` when one is set. Without one the page is open, so set one
when the port is reachable beyond your LAN. Every source change is reported to the repository
(`PUT /v1/ingest/sources/{key}`), and that is what the app shows as the feed's source health.

## Configuration (environment)

| Variable | Default | |
|---|---|---|
| `SCRAPER_DB` | `sqlite:////data/scraper.db` | SQLAlchemy URL (sources and runs) |
| `SCRAPER_REPOSITORY_URL` | `http://job-repository:8100` | The job repository to push to |
| `SCRAPER_INGEST_TOKEN` | *(empty)* | The repository's ingest token |
| `SCRAPER_INGEST_TOKEN_FILE` | *(unset)* | Read the token from this file when `SCRAPER_INGEST_TOKEN` is empty (bundled: the repository's generated `/data/ingest-token`, mounted read-only) |
| `SCRAPER_ADMIN_TOKEN` | *(empty)* | Token for the config page and `/v1/admin` |
| `JOB_SOURCES_DIR` | `/sources` | Folder for drop-in `<key>.py` sources |
| `SCRAPER_INTERVAL_SECONDS` | `43200` | Default time between two scrapes of a source (each source can override it on the config page), plus up to `SCRAPER_JITTER_RATIO` (0.1) of it |
| `SCRAPER_SCHEDULER_ENABLED` | `true` | Run the scrape loop in this process |

## Sources

A source is a `<key>.py` module with `NAME`, `URL`, `fetch_jobs()` and
`parse_title/company/description(html)`. It may also define `DOMAINS`, `fetch_page(url)`,
`JOB_PAGE_DELAY`, `fetch_description(url)`, `parse_salary(html)` and `parse_work_mode(html)`.
The scraper uses the fetch side and the repository the parse side. The full contract is in
`../packages/jobsources/careervault_jobsources/sources/__init__.py`.

There are two ways to add one:
- **Built in:** put the file in `packages/jobsources/careervault_jobsources/sources/`. This
  needs a rebuild of both images.
- **Drop-in:** put the file in `JOB_SOURCES_DIR` of the scraper and of the repository. It is
  picked up on the next scheduler tick, with no rebuild. A drop-in file with the same key as a
  built-in source replaces it. If the repository lacks the file, it parses the pages with its
  generic parser.

A module that is broken or missing shows up as `health: broken`, and the other sources keep
running.
