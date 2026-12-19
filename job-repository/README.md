# pica-job-repository

The Pica job repository. It ingests the raw job pages that the scraper (`../scraper`)
pushes, stores them, parses them with the source modules, and deduplicates and catalogues the
postings (sources, companies). It enriches postings with an LLM on demand and serves them as
a feed that clients read with a cursor. It does not scrape.

It is one process: FastAPI on SQLite (`JOB_REPOSITORY_DB`). It never imports the app. It
shares `pica_jobparse` (`../packages/jobparse`) with the app and
`pica_jobsources` (`../packages/jobsources`) with the scraper.

## Run

```sh
pip install -e ../packages/jobparse -e ../packages/jobsources -e ".[dev]"
JOB_REPOSITORY_DB=sqlite:///./repository.db JOB_REPOSITORY_INGEST_TOKEN=dev JOB_SOURCES_DIR=../sources \
  python -m pica_job_repository   # :8100 (PORT=... to change it)
pytest && ruff check .
```

To build the Docker image, run this from the repo root: `docker build -f job-repository/Dockerfile -t picajob-job-repository .`
Mount `/data` for the database and `/sources` for drop-in sources.

## Bundled or remote

- **Bundled:** the root `docker-compose.yml` runs it with the scraper,
  on the private compose network. Its port is not published. It keeps the scraper's old
  volume and `scraper.db`, so the postings from before the split carry over. No ingest token
  needs configuring: one is generated into `/data/ingest-token`, and the scraper reads it
  from the shared volume.
- **Remote:** run it where the apps can reach it, behind HTTPS, with `JOB_REPOSITORY_TOKEN`
  (for the apps) and `JOB_REPOSITORY_INGEST_TOKEN` (for the scraper) set. Each app sets
  `JOB_REPOSITORY_URL` and `JOB_REPOSITORY_TOKEN`. With `OPENROUTER_API_KEY` set, enrichment
  runs once per posting on the repository's key, and every client shares it.

## Configuration (environment)

| Variable | Default | |
|---|---|---|
| `JOB_REPOSITORY_DB` | `sqlite:////data/job-repository.db` | SQLAlchemy URL |
| `JOB_REPOSITORY_TOKEN` | *(empty)* | Bearer token required for the client endpoints. Leave it empty only when bundled on a private network. |
| `JOB_REPOSITORY_INGEST_TOKEN` | *(empty)* | Bearer token the scraper must send on `/v1/ingest`. When empty, it is generated into `JOB_REPOSITORY_INGEST_TOKEN_FILE`. Ingest is never open. |
| `JOB_REPOSITORY_INGEST_TOKEN_FILE` | `/data/ingest-token` | Where the generated ingest token is kept (mode 0600) |
| `JOB_REPOSITORY_RETENTION_DAYS` | `30` | Postings that no listing has shown for this long are pruned |
| `JOB_SOURCES_DIR` | `/sources` | Folder for drop-in `<key>.py` sources (their parse hooks) |
| `OPENROUTER_API_KEY` | *(empty)* | Enables enrichment (`JOB_REPOSITORY_OPENROUTER_API_KEY` also works) |
| `OPENROUTER_CHAT_MODEL` / `OPENROUTER_DECISION_MODEL` | `openai/gpt-4o-mini` / `typesafe/jev-1.14` | |

## API (`/v1`, contract snapshot in `openapi.json`, docs at `/v1/docs` while `JOB_REPOSITORY_TOKEN` is unset)

Clients (`JOB_REPOSITORY_TOKEN`):

| | |
|---|---|
| `GET /v1/meta` | Version, `retention_days`, `company_key_version`, `capabilities {extract, enrich}` |
| `GET /v1/sources` | Every source as the scraper last reported it: health, last run, next planned scrape |
| `GET /v1/postings?after=&limit=&source=&include_html=` | The feed (see below) |
| `GET /v1/categories` | Every role category `{key, label, count}`, including those with no postings |
| `GET /v1/postings/by-category?category=&after=&limit=&source=&include_html=` | The feed of one or more role categories (`category=` repeated). An unknown category answers 422. |
| `POST /v1/postings/{id}/enrich` | Hard skills (`technologies`) and interview steps (LLM). Computed once, then served in the feed. Answers 503 with no API key. |
| `POST /v1/extract {url}` | Parse one job page from a user URL (SSRF-guarded fetch) |
| `POST /v1/embeddable {url}` | Whether the page's headers allow showing it in an iframe (same guarded fetch); `false` when it cannot be fetched |

The scraper (ingest token):

| | |
|---|---|
| `PUT /v1/ingest/sources/{key}` | The source's status (name, health fields, plan) |
| `POST /v1/ingest/sources/{key}/seen {links}` | Marks the stored links as still listed and returns `{unknown}`, the links to fetch and push. |
| `POST /v1/ingest/postings {source, link, html}` | One raw job page. It is parsed with the source's module when this repository has it, else with the generic parser. Returns `{status: new \| known \| duplicate, id}`. A duplicate is the same offer (link domain, title, company) under another link of the source. |

### Feed semantics
- **Cursor:** `id` increases monotonically and is never reused. Request `after=<last id seen>` and keep `next_cursor` from the response. Items come oldest first, and pages stay stable while new postings arrive.
- **Retention:** a posting is pruned once no listing has shown it for `JOB_REPOSITORY_RETENTION_DAYS` (a background pass at start and then hourly, in batches of 500, so no request waits on it). A job that is still listed stays in the feed, and it is never published again as new.
- **Truncation:** `truncated: true` means the cursor is older than postings that were already pruned. The client was away too long and missed some, and the UI should say so.
- **Filtering:** `source=` can be repeated to filter by source. Keep one cursor per source so that subscribing to a new source backfills its retained postings.
- **Role category:** each posting carries `role_category`, one of a fixed, coarse set shared by every board (`pica_jobparse.text.role_category.ROLE_CATEGORIES`: engineering, data, infrastructure, qa, design, creative, management, marketing, sales, support, hr, finance, operations, other). It also carries `role_category_raw`, the board's own label. A source never chooses one of our categories. Its optional `parse_board_category` hook returns the board's label, which is always translated by `role_category_for`, using the source's `ROLE_CATEGORY_ALIASES` first, then keyword rules on the label, then on the title, then `other`. Without the hook, the page's JSON-LD `occupationalCategory` is used. `/v1/postings/by-category` uses the same cursor as the feed, so keep one cursor per set of categories. Postings stored before categories existed are categorised once at startup, from their stored page.
- **Company:** each posting carries `company: {id, name}`. The `id` is deterministic: `pica_jobparse.text.company.company_key` of the name, which normalises it (case, accents, punctuation) and drops a trailing legal form (`Sp. z o.o.`, `S.A.`, `Ltd`, `GmbH`, ...), for example `cd-projekt-red`. The app derives the same id from the same name without coordinating. There is no fuzzy matching, so a typo yields a different company. A change to the function bumps `company_key_version`.
