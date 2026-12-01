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

### Adding a job board

Drop a `<key>.py` source module into `./sources`. It shows up on the scraper's config page
(`http://<pi>:8100/`), where sources are turned on or off, given their own interval and run on
demand. The module contract is in
`scraper/careervault_scraper/sources/__init__.py`. The new source then appears under
Settings > Sources.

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
3. Check Settings > Sources. The feed line should show **managed** and **connected**. A wrong
   token shows up there as an error.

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
`SCRAPER_TOKEN`. `SCRAPER_ALLOW_RUN_NOW=false` hides the app's "Scrape" buttons (the app then offers
"Sync now"). See `scraper/README.md` for all the settings.

## Development

- Backend: `backend/README.md`
- Scraper: `scraper/README.md`
- Shared parsing package: `packages/jobparse/README.md`
- Frontend: `frontend/` (`npm run dev`)
