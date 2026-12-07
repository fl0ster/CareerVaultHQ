# CareerVaultHQ
Your job search organised. Fully Yours.

## Run it (Raspberry Pi / Docker Compose)

```sh
cp .env.example .env          # set OPENROUTER_API_KEY; COMPOSE_PROFILES=scraper is the default
docker compose up -d          # app on :8000
```

The stack: the app (API and UI), its RQ worker and scheduler, Redis, and the **job scraper**.
The scraper (`scraper/`) scrapes the job boards and publishes the parsed postings as a feed.
The app pulls that feed every 15 minutes and only does the work that depends on you:
scoring, decisions, applications and CVs. Images are published by CI for `amd64`, `arm64`
and `arm/v7` (Raspberry Pi 2):

- `ghcr.io/fl0ster/careervaulthq`
- `ghcr.io/fl0ster/careervaulthq-scraper`

### Compose profiles (`COMPOSE_PROFILES` in `.env`)

| Profile | Services | Default |
|---|---|---|
| `scraper` | the bundled job scraper (own volume, `./sources` for drop-in sources) | on |
| `tools` | `sqlite-web` (:8080) and `redis-commander` (:8081) for debugging | off, to save memory on the Pi |

For one-off debugging, run `docker compose --profile tools up -d`, then `docker compose --profile tools down`.
The tools have no sign-in and expose the whole database to anyone on your network, so keep
them off.

### Signing in

Anyone on your Wi-Fi can reach the Pi, so the app has a sign-in. The first visit to
`http://<pi>:8000` creates the account. Visit it right after installing or upgrading, because
until then the first visitor gets to create it. After that the account is the only one, and
there is nothing to set in `.env`.

Forgot the password? This prints a new one and signs out every browser:

```sh
docker compose exec careervaulthq python -m app.services.auth reset-password <username>
```

### Adding a job board

Drop a `<key>.py` source module into `./sources`. It shows up on the scraper's config page
(`http://<pi>:8100/`), where sources are turned on or off, given their own interval and run on
demand. The module contract is in
`scraper/careervault_scraper/sources/__init__.py`. Its postings reach the Jobs page with the
next sync.

### Switching to a managed scraper

The app talks to the scraper only over HTTP (`/v1`), so the bundled scraper and a managed
one are interchangeable:

1. In `.env`, set the service and its token:
   ```sh
   SCRAPER_URL=https://scraper.example.com
   SCRAPER_TOKEN=<token from the service>
   ```
2. Remove `scraper` from `COMPOSE_PROFILES` (for example, leave it empty), then run
   `docker compose up -d --remove-orphans`.
3. Press **Sync** on the Jobs page. A notice appears there only if something is wrong, for
   example an unreachable scraper or a rejected token.

On its next sync the app notices the new origin and reads the new feed from the start. Jobs it
already has are skipped. Company IDs are derived from the name (`company_key`), so companies,
tags and notes carry over unchanged. Only public job postings come from the managed service;
nothing about you is sent to it.

To switch back, clear `SCRAPER_URL` and `SCRAPER_TOKEN`, add `scraper` to `COMPOSE_PROFILES`
again, and run `docker compose up -d`.

### Running your own managed scraper

The scraper image is the managed service. Run it anywhere with a token and give each app
install the URL and token:

```sh
docker run -d -p 8100:8100 -v scraper-data:/data \
  -e SCRAPER_TOKEN=<long random secret> -e SCRAPER_ADMIN_TOKEN=<another secret> \
  -e OPENROUTER_API_KEY=<key for enrichment> \
  ghcr.io/fl0ster/careervaulthq-scraper:main
```

Always set `SCRAPER_TOKEN` when the service is reachable from outside, and put it behind
HTTPS. Set a separate `SCRAPER_ADMIN_TOKEN` for its config page (`/`), because clients share
`SCRAPER_TOKEN`. See `scraper/README.md` for all the settings.

### Updating

When a newer release is out, a "New version" ribbon appears on the dashboard card in the
menu; click it for these steps. The server asks GitHub for the latest release every few
hours. Set `UPDATE_CHECK=false` in `.env` to turn that off.

```sh
cd <the folder with docker-compose.yml>
docker compose pull      # download the new images
docker compose up -d     # restart on them; the data volume is kept, migrations run on start
docker image prune -f    # optional: free the space of the old images
```

The image tags you can put in `IMAGE=`:

| Tag | Follows |
| --- | --- |
| `latest` (default) | every release |
| `1.2` | patch releases of 1.2 only |
| `1.2.3` | that release, never moves |
| `main`, `edge` | every merge to main, released or not |

To update automatically, run [Watchtower](https://containrrr.dev/watchtower/) next to it,
e.g. `docker run -d --name watchtower -v /var/run/docker.sock:/var/run/docker.sock containrrr/watchtower careervaulthq careervaulthq-worker careervaulthq-scheduler`.

## Releases

Every merge to `main` is a release. CI tags the next semantic version (`vX.Y.Z`), publishes a
GitHub Release with generated notes, and pushes the images as `X.Y.Z`, `X.Y`, `X` (not for
0.x) and `latest`. The merged PR's label picks the bump:

| Label | Bump |
| --- | --- |
| `release:major` | breaking change: `1.4.2` to `2.0.0` |
| `release:minor` | new feature: `1.4.2` to `1.5.0` |
| `release:patch` or no label | fix: `1.4.2` to `1.4.3` |
| `skip-release` | no release (images still go to `main` and `edge`) |

The first release is `v0.1.0`. Create the labels once:

```sh
gh label create release:major --color B60205 --description "Next release bumps the major version"
gh label create release:minor --color FBCA04 --description "Next release bumps the minor version"
gh label create release:patch --color 0E8A16 --description "Next release bumps the patch version (the default)"
gh label create skip-release  --color CCCCCC --description "Merging to main cuts no release"
```

## Run it as a managed service (multi-tenant, Postgres)

The self-hosted install above is a single user on SQLite, and stays that way. The same image
can also serve many users from one Postgres database. Each user is a tenant, every row carries
its `tenant_id`, and Postgres row-level security keeps tenants apart even if a query forgot
to filter. Each tenant pulls and matches the job feed on its own.

```sh
# .env: POSTGRES_PASSWORD=<secret>  APP_DB_PASSWORD=<another secret>
docker compose -f docker-compose.yml -f docker-compose.managed.yml up -d
```

- `DATABASE_URL=postgresql+psycopg://...` switches the database. The Postgres driver is in the
  amd64 and arm64 images (it has no armv7 wheels). Locally, use `pip install -e ".[postgres]"`.
- The app must connect as an ordinary role, not a superuser and not `BYPASSRLS`. With
  `MULTITENANT=true`, it refuses to start otherwise. `scripts/postgres-init.sh` creates one.
- `MULTITENANT=true` opens sign-up. Each new account gets a tenant of its own. The session
  cookie is marked Secure, so the service must be served over HTTPS. Put a TLS-terminating
  reverse proxy in front of it, which is why the override file publishes no port.
- There is **no scheduler**. While a user has Pica open, their visits queue their feed syncs,
  scoring and Gmail checks (`app/scheduler/visit.py`), so an account nobody uses costs nothing.
- Optional guardrails, managed only, so no single account can run up the AI bill:

  | Setting | What it does |
  |---|---|
  | `MAX_TENANTS` | stops sign-up at this many accounts |
  | `SIGNUP_INVITE_CODE` | sign-up needs this code |
  | `LLM_MONTHLY_LIMIT_USD` | each account's monthly AI allowance (`429` beyond it) |
  | `EVALUATION_DAILY_CAP` | jobs scored automatically per account per day, newest first |
  | `EVALUATION_MAX_AGE_DAYS` | older jobs are never scored automatically |
  | `SENTRY_DSN` | error reports to Sentry (any install; amd64/arm64 images) |

  Sign-in and sign-up are rate-limited per IP.
- `python -m app.services.tenants list | set-plan <user> <free|unlimited>` manages accounts, and
  `python -m app.services.kpis report` prints the launch KPIs.
- **On AWS:** `deploy/aws` holds the Terraform of a near-free serverless setup, about $5 a
  month while nobody uses it. The app and the scraper run on Lambda; background jobs go through
  SQS and Postgres, with no Redis. Aurora Serverless v2 pauses when idle, and files go to S3,
  where each tenant can reach only its own. [docs/managed-aws.md](docs/managed-aws.md) has
  the design, the cost model and the runbook.
- Upgrading a self-hosted database moves all existing data to the `default` tenant, which is
  what a single-tenant install uses.

## Development

- Backend: `backend/README.md`
- Scraper: `scraper/README.md`
- Shared parsing package: `packages/jobparse/README.md`
- Frontend: `frontend/` (`npm run dev`)
