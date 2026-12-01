# CareerVaultHQ backend

FastAPI REST API that also serves the built React/Vite frontend.

## Setup

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ../packages/jobparse   # shared parsing package (uv picks it up by itself)
pip install -e ".[dev]"
cp .env.example .env
```

User-independent parsing (salary, work mode, company-name normalisation, technology keys
and the LLM extractions of technologies and interview steps) lives in the shared
`packages/jobparse` (`careervault_jobparse`), which the scraper service will use as well. It
has its own tests: `cd packages/jobparse && pytest`.

## Job feed (scraper service)

Scraping happens in a separate service, `scraper/` (see its README). The app never scrapes;
it pulls parsed postings from the scraper's feed (`SCRAPER_URL`, default the bundled
`http://scraper:8100`) every `FEED_SYNC_INTERVAL_SECONDS`, one cursor per source. To switch
to a managed scraper, set `SCRAPER_URL` and `SCRAPER_TOKEN` (step by step: "Switching to a
managed scraper" in the root README). On the next sync the app notices
the new origin and resets its cursors. Company ids need nothing: every scraper derives
them from the name with the same `company_key`. For local development, run
the scraper next to the API: `cd scraper && python -m careervault_scraper`.

## Development

Run the API with auto-reload:

```bash
uvicorn app.main:app --reload
```

Run the Vite dev server separately (`npm run dev` in `frontend/`). CORS is
preconfigured for `http://localhost:5173`. In the frontend, call the API at
`/api/...`; add a Vite proxy to `http://localhost:8000` if you want to avoid
hard-coding the host.

## Production-style run (API + frontend from one server)

```bash
cd frontend && npm run build && cd ../backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The server mounts `frontend/dist`:

- `/assets/*` are served as static files.
- `/api/*` routes go to FastAPI (docs at `/api/docs`).
- Every other path returns `index.html` so client-side routing works.

If `frontend/dist` does not exist the SPA mount is skipped and only the API runs.

## Tests

```bash
pytest
```

## Layout

```
app/
  main.py          app factory, middleware, router wiring
  config.py        settings loaded from env / .env
  spa.py           static + SPA fallback for the Vite build
  queue.py         Redis connection + RQ queue (API side)
  workers/         Background worker entrypoint
    worker.py      RQ worker for the single job queue (LaTeX, feed syncs, ...): python -m app.workers.worker
  tasks/latex.py   pdflatex compile step executed by the worker
  tasks/ingest.py  worker jobs ingest_postings() (job feed sync, scheduled by scheduler/feed.py) and
                   scrape() (POST /api/scrape: scraper "run now", then a sync): pages each
                   subscribed source's postings from its cursor into jobs + job_parse_results,
                   mirrors companies, queues evaluations newest first
  tasks/parse/     worker job parse_job() for hand-entered jobs (manual.py), and enrich_job():
                   technologies + interview steps of a shortlisted job (via the scraper for feed
                   jobs, locally for manual ones)
  tasks/cv/        CV tailored to one parsed job (worker job generate_cv): history.py builds the
                   coherent timeline from relevance-scored roles, render.py fills cv_template.tex,
                   generate.py orchestrates the OpenRouter calls and the pdflatex compile
  tasks/cv_import/ CV PDF import preview (worker job import_cv, POST /api/cv-import): pypdf text +
                   link annotations -> one structured chat extraction -> validated candidate
                   details + work history in the shapes PUT /api/candidate-details and
                   POST /api/work-history/json accept; nothing is saved
  tasks/gmail/     Gmail rejection monitor (worker job check_rejection_mails, scheduled by
                   scheduler/gmail.py): Jev is_rejection -> chat extraction of company/role ->
                   unique match against open applications -> REJECTED event (source "gmail")
  integrations/scraper/  HTTP client of the scraper service's /v1 API (the job feed) and the
                   app's copy of its contract
  integrations/gmail/  Apps Script web app (apps_script.gs, pasted into the monitored Google
                   account) and its HTTP client; setup instructions live in Settings > Gmail monitor
  services/
    openrouter.py  OpenRouter client (chat completions + Jev decisions); logs every call to
                   the openrouter_calls table. Routes/tasks use OpenRouterService directly;
                   /api/openrouter/* exposes it over HTTP
    companies.py   companies by deterministic id: company_key(name) (shared with the scraper),
                   so feed jobs, manual jobs, the career and e-mails meet on the same rows
    sources.py     mirrors the feed's sources into scrape_sources (enabled = subscription) and
                   aggregates relevance per source (/api/sources)
  api/
    __init__.py    aggregates routers under /api
    routes/        one module per resource (health.py, latex.py, jobs.py, companies.py, ...)
tests/
```

## Docker (Raspberry Pi 2 / ARMv7)

The `Dockerfile` at the repo root builds the frontend in a Node stage (natively on
your workstation) and packages it with the API in a `python:3.12-slim` image for
`linux/arm/v7`. See the comments in `Dockerfile`, `docker-compose.yml` and
`build-pi.sh` at the repo root.

```bash
# on your workstation (Docker Desktop with buildx)
./build-pi.sh                       # -> careervaulthq-latest.tar.gz
scp careervaulthq-latest.tar.gz pi@raspberrypi:~
# on the Pi
gunzip -c careervaulthq-latest.tar.gz | docker load
docker compose up -d                # copy docker-compose.yml to the Pi first
```

The SQLite database lives in the `/data` volume. `uvicorn[standard]` extras
(uvloop, httptools, watchfiles) are dev-only because they have no ARMv7 wheels.
