# careervault-scraper

The CareerVaultHQ job scraper as a standalone service. It scrapes job boards, parses each
posting, deduplicates postings, resolves companies and serves the result as a feed that
clients read with a cursor. The same image runs next to the app on a Raspberry Pi (bundled)
or as a managed service that many app installs pull from.

It is one process: FastAPI plus an asyncio scheduler, on SQLite (`SCRAPER_DB`). There is no
Redis and no worker. It never imports the app. Both depend only on the shared
`careervault_jobparse` package (`../packages/jobparse`).

## Run

```sh
pip install -e ../packages/jobparse -e ".[dev]"
SCRAPER_DB=sqlite:///./scraper.db SCRAPER_EXTRA_SOURCES_DIR=./sources python -m careervault_scraper  # :8100
pytest && ruff check .
```

Docker (build from the repo root): `docker build -f scraper/Dockerfile -t careervaulthq-scraper .`
Mount `/data` for the database and `/sources` for drop-in sources.

## Bundled or managed

The same image runs both ways:

- **Bundled:** the `scraper` profile of the root `docker-compose.yml` runs it next to the app
  on the Pi, on the private compose network. No token is needed, and the app's default
  `SCRAPER_URL` is `http://scraper:8100`.
- **Managed:** run it on a host the app installs can reach, with `SCRAPER_TOKEN` set, HTTPS
  in front of it and an admin account for the config page (below). You may set
  `SCRAPER_ALLOW_RUN_NOW=false` so clients cannot trigger scrapes. The managed service on AWS
  runs it as two Lambdas on Postgres (`SCRAPER_LAMBDA_ROLE`; see `docs/managed-aws.md`).
  Each app sets `SCRAPER_URL` and `SCRAPER_TOKEN` (see "Switching to a managed scraper" in
  the root README). With `OPENROUTER_API_KEY` set, enrichment runs once per posting on the
  service's key and is shared by every client.

The image is published by CI as `ghcr.io/fl0ster/careervaulthq-scraper` for `amd64`, `arm64`
and `arm/v7`.

## Config page

`http://<host>:8100/` (also `/admin`) is the operator's page. It shows:

- **Sources:** turn scheduled scrapes on or off, set a source's interval (empty uses the default),
  "Run now" (it also runs a disabled source and ignores `SCRAPER_ALLOW_RUN_NOW`), health, and
  last and next runs.
- **Recent runs:** status, duration, listed, new, known and unfetched counts (updated while a run is going), and errors.
- **Settings:** the default interval, jitter, retention, whether clients may run now, and the
  enrichment models. A value changed here beats the environment's until you reset it; the
  page shows where each value comes from (default, environment or changed here). A new
  default interval re-plans the sources that use it.
- **Service:** the rest of the effective settings and the feed size. Secrets appear only as
  "set" or "not set". These come from the environment, so change them there and restart.

**Signing in.** The page has admin accounts of its own, unrelated to CareerVaultHQ accounts.
Create one, or reset its password, from the command line; it prints a new random password
once:

```sh
docker compose exec scraper python -m careervault_scraper admin reset-password <username>
```

(On AWS: the tick function's `admin-reset-password` event, see `docs/managed-aws.md`.)
Signing in sets an HttpOnly, SameSite=Strict session cookie for 12 hours (Secure over HTTPS).
10 failed sign-ins for a username within 10 minutes lock it for 10 minutes. Changes made
with the cookie must come from the page itself (`Origin`).

Until an admin account exists, the page takes the older token instead: `SCRAPER_ADMIN_TOKEN`,
or `SCRAPER_TOKEN` when no admin token is set, and it is open when neither is set (the
bundled default on a private network). Once an account exists, `SCRAPER_TOKEN` no longer
opens it: clients share that token, and they must not be able to change sources.
`SCRAPER_ADMIN_TOKEN` keeps working for scripts.

The page calls `/v1/admin/*`: `config`, `PATCH settings`, `DELETE settings/{key}`, `sources`,
`PATCH sources/{key}`, `sources/{key}/run` and `runs`; and `/admin/login`, `/admin/logout`
and `/admin/me`. These endpoints are not part of the feed contract.

The app has no scraping settings. Its Jobs page has a **Sync** button that pulls the feed,
and it shows a notice only when the feed has a problem. All scraping configuration lives here.

## Configuration (environment)

| Variable | Default | |
|---|---|---|
| `SCRAPER_DB` | `sqlite:////data/scraper.db` | SQLAlchemy URL (SQLite, or `postgresql+psycopg://...` on amd64/arm64) |
| `SCRAPER_TOKEN` | *(empty)* | Bearer token required on `/v1`. Leave it empty only when bundled on a private network. |
| `SCRAPER_ADMIN_TOKEN` | *(empty)* | Token for the config page and `/v1/admin`, for scripts. Until an admin account exists, falls back to `SCRAPER_TOKEN`. |
| `SCRAPER_EXTRA_SOURCES_DIR` | `/sources` | Folder for drop-in `<key>.py` sources |
| `SCRAPER_INTERVAL_SECONDS` | `43200` | Default time between two scrapes of a source (per-source override on the config page), plus up to `SCRAPER_JITTER_RATIO` (0.1) of it |
| `SCRAPER_RETENTION_DAYS` | `30` | Postings not seen in any listing for this long are pruned |
| `SCRAPER_ALLOW_RUN_NOW` | `true` | Whether `POST /v1/sources/{key}/run` is allowed |
| `SCRAPER_SCHEDULER_ENABLED` | `true` | Run the scrape loop in this process |
| `SCRAPER_LAMBDA_ROLE` | *(empty)* | AWS Lambda only: `api` or `tick` (with `SCRAPER_TICK_FUNCTION`, `SCRAPER_TICK_BUDGET_SECONDS`, `SCRAPER_TICK_PERIOD_SECONDS`, `SCRAPER_DB_NULL_POOL`) |
| `OPENROUTER_API_KEY` | *(empty)* | Enables enrichment (`SCRAPER_OPENROUTER_API_KEY` also works) |
| `OPENROUTER_CHAT_MODEL` / `OPENROUTER_DECISION_MODEL` | `openai/gpt-4o-mini` / `typesafe/jev-1.14` | |

## Sources

A source is a `<key>.py` module with `NAME`, `URL`, `fetch_jobs()` and
`parse_title/company/description(html)`. It may also define `DOMAINS`, `fetch_description(url)`,
`parse_salary(html)` and `parse_work_mode(html)`. The full contract is in
`careervault_scraper/sources/__init__.py`.

There are two ways to add one:
- **Built in:** put the file in `careervault_scraper/sources/`. This needs an image rebuild.
- **Drop-in:** put the file in `SCRAPER_EXTRA_SOURCES_DIR`. It is picked up on the next scheduler tick, with no rebuild. A drop-in file with the same key as a built-in source replaces it.

A module that is broken or missing shows up as `health: broken` instead of stopping the
other sources.

## API (`/v1`, contract snapshot in `openapi.json`, docs at `/v1/docs`)

| | |
|---|---|
| `GET /v1/meta` | Version, `retention_days`, `company_key_version`, `capabilities {run_now, extract, enrich}` |
| `GET /v1/sources` | Every source, with its health, last run and next planned scrape |
| `POST /v1/sources/{key}/run` | Make the source due now (202). Answers 403 when run now is disabled. |
| `GET /v1/postings?after=&limit=&source=&include_html=` | The feed (see below) |
| `POST /v1/postings/{id}/enrich` | Technologies and interview steps (LLM). Computed once, then served in the feed. Answers 503 with no API key. |
| `POST /v1/extract {url}` | Parse one job page from a user URL (SSRF-guarded fetch) |

### Feed semantics
- **Cursor:** `id` increases monotonically and is never reused. Request `after=<last id seen>` and keep `next_cursor` from the response. Items come oldest first, and pages stay stable while new postings arrive.
- **Retention:** a posting is pruned once no listing has shown it for `SCRAPER_RETENTION_DAYS`. A job that is still listed stays in the feed, and it is never published again as new.
- **Truncation:** `truncated: true` means the cursor is older than postings that were already pruned. The client was away too long and missed some, and the UI should say so.
- **Filtering:** `source=` can be repeated to filter by source. Keep one cursor per source so that subscribing to a new source backfills its retained postings.
- **Company:** each posting carries `company: {id, name}`. The `id` is deterministic: `careervault_jobparse.text.company.company_key` of the name, which normalises it (case, accents, punctuation) and drops a trailing legal form (`Sp. z o.o.`, `S.A.`, `Ltd`, `GmbH`, ...), for example `cd-projekt-red`. Every scraper, and the app, derives the same id from the same name without coordinating. There is no fuzzy matching, so a typo yields a different company. A change to the function bumps `company_key_version`.
