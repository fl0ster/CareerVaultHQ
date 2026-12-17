# CareerVaultHQ
Your job search organised. Fully Yours.

## Run it (Raspberry Pi / Docker Compose)

```sh
cp .env.example .env          # set OPENROUTER_API_KEY
docker compose up -d          # app on :8000
```

The stack: the app (API and UI), its RQ worker and scheduler, Redis, the **job repository**
and the **scraper**. The scraper (`scraper/`) scrapes the job boards and pushes the raw pages
to the job repository (`job-repository/`), with a secret only it holds. The repository parses
and catalogues them and publishes them as a feed. The app pulls that feed every 15 minutes
and only does the work that depends on you: scoring, decisions, applications and CVs. Images
are published by CI for `amd64`, `arm64` and `arm/v7` (Raspberry Pi 2):

- `ghcr.io/fl0ster/careervaulthq`
- `ghcr.io/fl0ster/careervaulthq-job-repository`
- `ghcr.io/fl0ster/careervaulthq-scraper`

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
demand. The scraper uses its fetch hooks and the job repository its parse hooks, so both mount
the folder. The module contract is in
`packages/jobsources/careervault_jobsources/sources/__init__.py`. Its postings reach the Jobs
page with the next sync.

### Running your own job repository

Run the repository image anywhere with two secrets: a read token for the apps and an ingest
token for the one scraper that fills it. Then run that scraper anywhere, pointed at it:

```sh
docker run -d -p 8100:8100 -v job-repository-data:/data \
  -e JOB_REPOSITORY_TOKEN=<read secret> -e JOB_REPOSITORY_INGEST_TOKEN=<ingest secret> \
  -e OPENROUTER_API_KEY=<key for enrichment> \
  ghcr.io/fl0ster/careervaulthq-job-repository:main

docker run -d -p 8101:8100 -v scraper-state:/data \
  -e SCRAPER_REPOSITORY_URL=https://<repository> -e SCRAPER_INGEST_TOKEN=<ingest secret> \
  -e SCRAPER_ADMIN_TOKEN=<secret for its config page> \
  ghcr.io/fl0ster/careervaulthq-scraper:main
```

Put the repository behind HTTPS when it is reachable from outside. The Terraform in
`deploy/aws/job-repository` does all of this on AWS, Caddy included. See
`job-repository/README.md` and `scraper/README.md` for all the settings.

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
- `MULTITENANT=true` opens sign-up. Each new account gets a tenant of its own, and the
  scheduler runs the periodic jobs for every tenant. The session cookie is marked Secure, so
  the service must be served over HTTPS. Put a TLS-terminating reverse proxy in front of it,
  which is why the override file publishes no port.
- Upgrading a self-hosted database moves all existing data to the `default` tenant, which is
  what a single-tenant install uses.

### Invites, early access and the admin console

Sign-up is invite only (`INVITE_ONLY=true`, the default with `MULTITENANT=true`). A new account
needs a single-use invite code. People without one can leave their e-mail on the sign-up page
("Sign me up for early access"). The admin console at `/admin` lists those requests. It also
generates invite codes and manages accounts: it shows each account's token use and cost, grants
more tokens and deletes an account with all its data.

Each account has an LLM token allowance. Its invite code sets the starting amount, and only an
administrator adds to it. The allowance never renews. When it runs out, AI features pause, and
the rest of the app keeps working. Accounts from before this change start with no tokens, so
grant them some from the console.

Make the first administrator from the server. If the account doesn't exist yet, the command
creates it and prints its password:

```sh
docker compose exec careervaulthq python -m app.services.auth create-admin <username>
```

The console link then appears in the app's menu. Set `INVITE_ONLY=false` to open sign-up to
everyone. Accounts created that way start with no tokens.

## Development

- Backend: `backend/README.md`
- Job repository: `job-repository/README.md`
- Scraper: `scraper/README.md`
- Shared parsing package: `packages/jobparse/README.md`
- Shared source modules: `packages/jobsources/README.md`
- AWS deployment of the job repository: `deploy/aws/job-repository/README.md`
- Frontend: `frontend/` (`npm run dev`)

## Licence

The code is free software under the [GNU Affero General Public License v3.0 or later](LICENSE).
If you host a modified version for other people, you must offer them its source.

The Pica name, the magpie and the brand art are not under the AGPL: they are © Filip Loster,
all rights reserved. You may run Pica and self-host a modified copy for yourself with the brand in
place. A fork you publish or host for others needs its own name and art. See [`BRAND.md`](BRAND.md).
