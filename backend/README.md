# Pica backend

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
`packages/jobparse` (`pica_jobparse`), which the job repository uses as well. It
has its own tests: `cd packages/jobparse && pytest`.

## Job feed (job repository)

Jobs come from a separate service, the job repository (`job-repository/`, see its README),
which the scraper (`scraper/`) fills. The app never scrapes; it pulls parsed postings from
the repository's feed (`JOB_REPOSITORY_URL`, default the bundled `http://job-repository:8100`)
every `FEED_SYNC_INTERVAL_SECONDS`, one cursor per source and role category. Only the
categories the user opted in to on the Jobs page are pulled (`/api/job-categories`); until
they choose, or if they skip, nothing is ingested. To use a remote repository, set
`JOB_REPOSITORY_URL` and `JOB_REPOSITORY_TOKEN` (step by step: "Switching to a remote job
repository" in the root README; the old `SCRAPER_URL` / `SCRAPER_TOKEN` names still work).
On the next sync the app notices the new origin and resets its cursors. Company ids need
nothing: they derive from the name with the same `company_key` everywhere. For local
development, run the repository next to the API: `cd job-repository && python -m
pica_job_repository`.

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

Every test gets a temporary SQLite file. `TEST_DATABASE_URL` runs the suite on another
database instead (emptied first), with its driver installed.

## Tenants

Every per-user table has a `tenant_id` (`app.tenancy.TenantMixin`). The ORM filters every
select, update and delete to the current tenant, and fills in `tenant_id` on new rows. The
current tenant comes from:

- the signed-in user's tenant (`app.api.auth.require_user`). The install's one account owns
  the `default` tenant;
- an RQ job's `meta["tenant"]` (`app.queue.TenantQueue` and `TenantJob`);
- the scheduler, which ticks each tenant in turn (`run_scheduler(tenants=...)`; by default
  just `default`).

Code that runs outside these (a new thread, or a script) must call `tenant_context(...)`.
Natural keys (a job's link, a company id, a mail's message id) are unique per tenant only.

## Building on the app

Another deployment can reuse the app as a library and add to it, without changes here:

- `app.api.build_api_router(auth_router, extra_routers)` and `app.main.create_app(api_router)`:
  swap the sign-in routes and add routers of its own (helpers in `app.api.auth`: `require_user`,
  `sign_in`, `signed_in_state`; `app.services.auth.create_account`);
- `app.services.llm_access.set_status_policy(...)`: replace the monthly allowance;
- `app.scheduler.scheduler.main(tenants=...)`: tick other tenants than `default`;
- `app.db.add_version_location(path)`: run a migration branch of its own after ours.

## Database migrations

The schema is managed by [Alembic](https://alembic.sqlalchemy.org/) (`app/migrations/`). The
API, the worker and the scheduler upgrade the database to the latest revision on startup
(`app.db.init_db`), so a deploy needs no separate migration step. The baseline revision
(`0015`) creates the whole schema; it squashes the earlier revisions and keeps the id of the
last one, so databases migrated before the squash stay current. Older databases are not
upgraded: recreate them.

Every change to `app/models.py` needs a revision; `tests/test_db.py` fails until the
migrations produce the models' schema. From `backend/` (uses `DATABASE_URL`):

```bash
alembic revision --autogenerate -m "add foo to bar"   # then review the generated script
alembic upgrade head                                   # apply locally (startup does it too)
alembic check                                          # models and migrations agree
```

SQLite cannot alter most of a table, so scripts use batch mode
(`with op.batch_alter_table(...)`), which rebuilds the table; foreign keys are off while a
migration runs. Autogenerate does not see renames or data moves: write those by hand.

## Layout

```
app/
  main.py          app factory, middleware, router wiring
  db.py            engine/sessions; init_db() runs the Alembic migrations
  migrations/      Alembic environment and revisions (versions/)
  config.py        settings loaded from env / .env
  spa.py           static + SPA fallback for the Vite build
  queue.py         Redis connection + RQ queue (API side)
  workers/         Background worker entrypoint
    worker.py      RQ worker for the single job queue (LaTeX, feed syncs, ...): python -m app.workers.worker
  tasks/latex.py   pdflatex compile step executed by the worker
  tasks/ingest.py  worker job ingest_postings() (job feed sync; scheduled by scheduler/feed.py and
                   on demand via POST /api/feed/sync): pages each source's postings from its
                   cursor into jobs + job_parse_results, queues evaluations newest first
  tasks/parse/     worker job parse_job() for hand-entered jobs (manual.py), and enrich_job():
                   technologies + interview steps of a shortlisted job (via the scraper for feed
                   jobs, locally for manual ones)
  tasks/cv/        CV tailored to one parsed job (worker job generate_cv): history.py builds the
                   coherent timeline from relevance-scored roles, render.py fills the template of
                   the CV's theme (themes/: classic.tex is the base, the others share its macros;
                   picked in CV settings, overridable per application), generate.py orchestrates
                   the OpenRouter calls and the pdflatex compile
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
    openrouter.py  LLM client (chat completions + Jev decisions) for OpenRouter or a self-hosted
                   provider (app/llm_providers.py); OpenRouter calls ask for zero data retention
                   (LLM_PRIVACY). Sums every call into
                   hourly totals (openrouter_usage). Routes/tasks use OpenRouterService directly;
                   GET /api/openrouter/cost reports the spend
    companies.py   companies by deterministic id: company_key(name) (shared with the scraper),
                   so feed jobs, manual jobs, the career and e-mails meet on the same rows
    sources.py     mirrors the feed's sources into scrape_sources (jobs reference them)
  api/
    __init__.py    aggregates routers under /api
    routes/        one module per resource (health.py, latex.py, jobs.py, companies.py, ...)
tests/
```

## Docker (Raspberry Pi 2 / ARMv7)

The `Dockerfile` at the repo root builds the frontend in a Node stage and packages it
with the API in a `python:3.12-slim` image. CI publishes it for `arm/v7`, `arm64` and
`amd64`; on the Pi, `docker compose up -d` pulls it (see the root `README.md`).

The SQLite database lives in the `/data` volume. `uvicorn[standard]` extras
(uvloop, httptools, watchfiles) are dev-only because they have no ARMv7 wheels.
