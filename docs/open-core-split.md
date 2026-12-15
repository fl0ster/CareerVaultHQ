# Splitting CareerVaultHQ into an open-source core and a private managed service

Status: proposal. Nothing in this PR changes code; it is the plan to review before the first step.

## The outcome

| | **`careervaulthq`** (this repo, public, GPL-3.0) | **`careervaulthq-cloud`** (new, private) |
|---|---|---|
| What | The self-hosted portal: one owner, SQLite, Docker Compose on a Pi | The managed service: landing page, sign-up, invites, admin console, token allowances, Postgres with row-level security, proprietary job-board scrapers |
| Contains | `backend/app`, `frontend/` (the app), `job-repository/`, `scraper/`, `packages/`, the open sources, `docker-compose.yml`, `design/` (app + mascot) | `core/` (this repo as a git submodule), `backend/pica_cloud/`, `frontend/` (landing, admin, cloud screens), `sources/` (boards), `deploy/`, `docker-compose.cloud.yml`, landing-demo |
| Knows about the other | No. It has extension points (the *edition*) and a default that is the self-hosted product. | Yes. It imports the core and plugs into its extension points. |
| Database | SQLite (core code stays portable SQLAlchemy, because the cloud runs it on Postgres) | Postgres, RLS, its own Alembic branch |

The rule is **the core never mentions the managed service**. Today the difference is made by
`settings.multitenant` checks (about 20 in the backend) and by flags such as `signup`, `admin` and
`mode === 'tokens'` in the frontend. In the split, each of those becomes an **extension point**
that the core defines with a self-hosted default, and the cloud repo supplies a different
implementation. Neither side checks which edition it is running in.

Keep the current repo as the public one, so stars, issues, releases, the GHCR image names and
existing self-hosters' `docker-compose.yml` keep working. The private repo is new, and its
history is extracted from this one with `git filter-repo`.

## Decide first

1. **The board scrapers are already public.** This repo is public, and `sources/justjoin.py`,
   `nofluffjobs.py`, `pracuj_it.py` and `bulldogjob.py` (and the landing page and multitenant
   code) are in its history and in any clones. Moving them makes *future* work private. It does
   not take back what is published, and rewriting public history is not worth it. If a source
   needs to stay secret, write a new one in the private repo.
2. **What self-hosters scrape after the move.** Without the four boards, the open scraper
   ships only `skillshot` plus the drop-in `./sources` contract. **Recommendation:** sell
   access to the managed job repository's feed. The app already supports this
   (`JOB_REPOSITORY_URL` + `JOB_REPOSITORY_TOKEN`; the "managed scraper" principle in
   `PRODUCT.md`). Self-hosters can still write their own sources. Update `README.md` and
   `PRODUCT.md` to say so in the same release.
3. **Licence.** You are the only contributor (`git shortlog`), so you hold the copyright and can
   combine the core with closed code. Running the cloud as a service is not distribution under
   GPL-3.0. The JavaScript bundle sent to browsers arguably *is* distribution, which matters only
   for code you don't own. To keep it that way, add a CLA (or DCO plus a licence grant) to
   `CONTRIBUTING.md` **before** taking outside PRs, and don't move the core to AGPL unless you
   mean to. (This is not legal advice.)

## How the cloud wraps the core

```
careervaulthq-cloud/
├── core/                      ← git submodule → careervaulthq (pinned SHA)
├── backend/
│   ├── pyproject.toml         ← depends on core as an editable path dependency
│   ├── pica_cloud/
│   │   ├── edition.py         ← CloudEdition: the cloud side of every extension point
│   │   ├── accounts.py        ← sign-up, invites, early access (from app/services/auth.py, admin.py)
│   │   ├── allowance.py       ← token allowance (from app/services/llm_access.py)
│   │   ├── database.py        ← RLS per-transaction setting, superuser check, advisory lock
│   │   ├── api/admin.py       ← admin console API (from app/api/routes/admin.py)
│   │   ├── models.py          ← InviteCode, EarlyAccessRequest, UserEntitlement
│   │   └── migrations/        ← Alembic branch "cloud" (depends_on core revisions)
│   └── tests/
├── frontend/
│   ├── package.json           ← npm workspace: "@pica/app" → ../core/frontend
│   ├── vite.config.ts         ← reuses the core's plugins, serves core *source* (HMR across both)
│   └── src/{main.tsx, landing/, admin/, signup/, cost/}
├── sources/                   ← the proprietary board modules (drop-in contract, unchanged)
├── deploy/aws/…               ← Terraform for the job repository
├── scripts/landing-demo/
├── Dockerfile                 ← FROM ghcr.io/fl0ster/careervaulthq:sha-<core SHA>
└── docker-compose.cloud.yml   ← used with -f core/docker-compose.yml, as today's managed file
```

**Why a submodule plus editable path dependencies.** The submodule pins an exact core commit,
so cloud builds are reproducible and CI knows which core it was tested with. The editable
dependencies mean you work on both at once: `uv sync` installs `core/backend` in editable mode,
and the cloud Vite config imports the core frontend's TypeScript source (not a built package).
A change under `core/` shows up immediately in the cloud dev server, API reload and tests. To
ship a core change:

1. Commit it inside `core/` on a branch and open the PR in the public repo.
2. After it merges, run `scripts/bump-core` in the cloud repo (`git -C core pull` plus a commit
   of the new pointer).
3. Cloud CI checks that the pinned SHA is on the core's `main`, so a cloud release never
   depends on an unpublished core commit.

The alternatives are worse: a git dependency on a package (`pip install git+…`, npm git deps)
needs a push and a reinstall for every core edit, and a fork or subtree turns the separation
into a merge job.

**Docker.** The cloud image starts `FROM` the core image built from the same SHA (CI already
publishes `sha-*` tags), so TeX Live and the core layers are reused. It then
`pip install`s `pica_cloud`, copies the cloud frontend build over the core's `dist`, and sets
`PICA_EDITION`. The cloud's scraper and job-repository images do the same with
`COPY sources /sources`, which is the existing drop-in mechanism, so the scraper code needs no
change.

**Compose.** Keep today's overlay pattern:
`docker compose -f core/docker-compose.yml -f docker-compose.cloud.yml up -d`. The cloud file
adds Postgres, swaps the images and sets `PICA_EDITION`. It replaces `docker-compose.managed.yml`.

## The extension point: an `Edition`

One object per process, chosen by an import path in the environment, used by the API, the RQ
worker, the scheduler and Alembic alike:

```python
# core: app/edition.py
class Edition(Protocol):
    accounts: AccountPolicy      # who may register, the new account's tenant, cookie flags
    tenants: TenantDirectory     # tenants the scheduler ticks
    allowance: AllowancePolicy   # llm_status(): may the LLM be called, and the allowance details
    updates: UpdateSource        # "New version" checks
    database: DatabaseHooks      # connect hook, per-transaction hook, migration lock, post-migrate checks
    migration_locations: list[str]
    def routers(self) -> list[tuple[APIRouter, str]]: ...   # extra API routes

@lru_cache
def get_edition() -> Edition:
    return import_string(get_settings().edition)()   # PICA_EDITION, default "app.edition:SelfHosted"
```

`SelfHosted` lives in the core and *is* today's non-multitenant behaviour. `CloudEdition` lives
in `pica_cloud.edition`. Routes get the edition with `Depends(get_edition)` (tests override it),
and services take it as an argument. Why not Python entry points: the edition would switch on
just because a package is installed, and every process (Alembic included) has to agree, so an
explicit setting is safer.

### Where each check goes

| Today (`settings.multitenant` / dialect check) | Extension point | Self-hosted (core) | Cloud |
|---|---|---|---|
| `services/auth.py` `register`: single account vs sign-up, invite codes, random tenant id | `accounts.register()` | first visit creates the only account, `DEFAULT_TENANT` | invite check, new `Tenant` per account, entitlements row |
| `api/auth.py` state flags `setup` / `signup` / `invite_only` / `admin` | `accounts.state()`; the core's `AuthState` keeps only `setup` | `setup` while no account exists | cloud frontend reads `/api/cloud/me` for admin and invite state |
| `api/auth.py` `/early-access` 404 when self-hosted | cloud router | route not registered | `pica_cloud.api` |
| `api/auth.py` cookie `secure=… or multitenant` | `accounts.secure_cookies` | from the request scheme | always |
| `api/routes/admin.py`, `services/admin.py` | `routers()` | not registered | moved whole to `pica_cloud` |
| `scheduler.list_tenants()` | `tenants.all()` | `[DEFAULT_TENANT]` | `SELECT id FROM tenants` |
| `queue_status.py` tenant filter | `tenants.queue_scope()` | `None` (the whole queue) | the current tenant |
| `services/llm_access.py` monthly USD vs tokens | `allowance.status()` | monthly USD cap, user-editable | token grant, admin-only |
| `services/updates.py`, `routes/version.py` | `updates` | GitHub release check | `NoUpdates` (route answers 404) |
| `db.py` superuser / BYPASSRLS refusal, advisory lock | `database.after_migrate()`, `database.migration_lock()` | SQLite file lock, `ANALYZE` | `pg_advisory_xact_lock`, RLS role check |
| `tenancy.py` `after_begin` → `set_config('app.tenant_id')` | `database.on_transaction()` | nothing | sets the RLS tenant |
| `services/openrouter.py` upsert, `applications.py:440`, `admin.py` usage | stays in core as a dialect dispatch table (`{"sqlite": …, "postgresql": …}`) | — | — |

The last row is deliberate. Making SQLAlchemy work on both databases is portability, not
product behaviour. The cloud runs core code on Postgres, so the core has to stay portable, and
the cloud CI enforces it (see below). It is a lookup by dialect, not a scattered `if`.

**Tenancy stays in the core data model.** Every core table keeps `tenant_id` (`TenantMixin`)
and the ORM filter in `tenancy.py`, and self-hosted always runs as `default`. Removing the
column from the core and having the cloud add it back would mean patching every core model and
migration from outside, which breaks on every core change. A constant column costs the Pi
nothing (`db.py` already runs `ANALYZE` for its planner), and it has no branches. What moves
out is everything that makes *more than one* tenant possible: account creation, RLS, the tenant
directory and the admin console.

### Database and migrations

- **The core keeps its single Alembic chain** (`0001`…`0011`, then `0012`…) and runs on SQLite.
  Revisions already applied stay unchanged, *including* the Postgres-only RLS block in `0004`
  and the invite tables of `0011`, because the managed production database has applied them.
  They are history, not live code. A future core baseline squash (a major version) can drop
  them once the cloud branch recreates them idempotently.
- **The cloud has an Alembic branch** (`branch_labels=("cloud",)`) in
  `pica_cloud/migrations`. Each revision uses `depends_on` to name the core revision it needs.
  `init_db` upgrades to `heads` across `edition.migration_locations` instead of `head` (a
  one-line core change). Both branches share the `alembic_version` table, one row per head.
- **Models that move:** `InviteCode` and `EarlyAccessRequest` go to `pica_cloud.models`, on the
  core's `Base` metadata so their foreign keys resolve. `User.is_admin` and
  `User.llm_tokens_granted` move to a 1:1 `user_entitlements` table that a cloud revision fills
  from the old columns. The old columns stay in the core schema, unused, until the squash.
  Autogenerate ignores them through `include_object`.
- RLS for **new** core tables: the cloud adds a revision that enables the
  `tenant_isolation` policy on them. A cloud CI test lists every table that has `tenant_id`
  and fails if any lacks the policy, so a new core table can't leak across tenants unnoticed.

### Frontend

The core frontend becomes an app that can be composed. Its default `main.tsx` is the
self-hosted product:

```tsx
// core: frontend/src/index.ts
export function renderPica(root: HTMLElement, ext: PicaExtensions = {}): void
export interface PicaExtensions {
  routes?: Record<string, ComponentType>       // '/', '/about', '/signup', '/admin'…, checked before the core's
  sidebarExtras?: ComponentType                // e.g. the admin console link
  costCard?: ComponentType<{ status: LlmStatus }>   // replaces the monthly-USD allowance card
  authFooter?: ComponentType                   // "no invite? leave your e-mail"
}
```

- **Core:** `/` opens the app (or the sign-in or first-run setup). No landing page, no
  `/signup`, no `/admin`, no token card. `AuthGate`, `Sidebar` and `AllowanceCard` lose their
  `signup`, `admin` and `mode` branches.
- **Cloud:** `main.tsx` calls `renderPica(root, { routes: { '/': Landing, '/about': Landing,
  '/signup': Signup, '/admin': lazy(AdminConsole) }, … })`. `frontend/src/landing` (2.3k lines
  with admin), `src/admin` and the token card move there, along with `design/landing` and
  `scripts/landing-demo`.
- `jobs/feed.ts`'s `managed` flag means a *remote job repository*, not the managed service.
  It stays in the core, renamed to `remote`.
- Vite in the cloud aliases `@pica/app` to `../core/frontend/src`, uses `resolve.dedupe:
  ['react', 'react-dom', '@tanstack/react-query']`, and imports the core's plugin list
  (React Compiler) from a shared `vite.plugins.ts`, so both builds compile the same way.

### Scrapers and the job repository

The `scraper` and `job-repository` services and the `jobsources` and `jobparse` packages are
the open plumbing and stay in the core. Only the board modules move. They already plug in via
`./sources` (`packages/jobsources/careervault_jobsources/sources/__init__.py`), so the move is
just copying files. `deploy/aws/job-repository` moves too, since it is how *you* run the managed
repository.

## CI and releases

- **Core CI:** unchanged lint and test, on SQLite. The `test-backend-postgres` job moves to the
  cloud. Image publishing and release tagging stay as they are.
- **Cloud CI:**
  1. Check out with the submodule.
  2. Check that `core` is pinned to a commit on core `main`.
  3. Run **the core's test suite under `PICA_EDITION=pica_cloud.edition:CloudEdition` on
     Postgres**. This is what lets the core drop its Postgres job without losing coverage.
  4. Run the cloud's own tests (tenancy isolation, RLS coverage, admin, sign-up, allowance).
  5. Build the cloud images `FROM` the core `sha-*` tags.
- Core tests that only assert multitenant behaviour (`test_admin.py`, and the multitenant parts
  of `test_auth.py`, `test_tenancy.py`, `test_llm_access.py`) move to the cloud. Core tests
  must not hard-code the edition, so they also pass when the cloud runs them.

## Steps

Each step can be merged on its own, and the app works after each one. Steps 1–4 happen in
*this* repo, before any repo exists, so the split itself (step 5) only moves files.

1. **Add the `Edition` seam with the self-hosted implementation only.** Add `app/edition.py`,
   `PICA_EDITION`, `get_edition`, and the `SelfHosted` policies built from today's
   non-multitenant branches. No behaviour change.
2. **Move the multitenant branches into an in-repo `CloudEdition`**, temporarily at
   `backend/pica_cloud/` beside `app/`. One PR per row of the table above. Delete
   `settings.multitenant` and `invite_only` from `config.py` last, so that `grep -r multitenant
   backend/app` returns nothing. Set `PICA_EDITION` in `docker-compose.managed.yml`. The
   Postgres CI job runs under it.
3. **Add the cloud Alembic branch and the model move** (`user_entitlements`, invite tables).
   Test it on a copy of the production database before deploying.
4. **Make the frontend composable** (`renderPica`, extension slots). Move landing, admin and
   the token card to `frontend-cloud/`, built by its own Vite config against `frontend/src`.
5. **Split the repos.**
   - `git filter-repo --path backend/pica_cloud --path frontend-cloud --path sources
     --path deploy --path design/landing --path scripts/landing-demo --path
     scripts/postgres-init.sh --path docker-compose.managed.yml` into `careervaulthq-cloud`,
     keeping their history, then add `core/` as a submodule and the cloud CI.
   - Delete those paths here. Keep `sources/README.md` and point it at the drop-in contract.
   - Bump the core's minor version, with release notes on the scraper change (decision 2).
6. **Deploy the managed service from the cloud repo** (same images, same database, so there is
   nothing to migrate beyond step 3). Retire the managed image build in core CI.
7. *Optional, later:* rename the Python package `app` → `pica`. A dependency named `app` is a
   collision waiting to happen. Keep `app.workers.worker` and `app.services.auth` shims for one
   major version, because self-hosters' `docker-compose.yml` and the README's
   `reset-password` command use those module paths.

## Risks

- **A new core table without RLS** leaks between tenants in the cloud. Mitigation: the cloud
  coverage test (every `tenant_id` table has the policy) fails the build.
- **Core code that only works on SQLite.** Mitigation: the cloud CI runs the full core suite on
  Postgres on every core bump, so it fails before deploy rather than in production.
- **Submodule friction** (detached HEAD, a forgotten bump). Mitigation: `scripts/bump-core`,
  the "pinned SHA is on main" check, and `git config submodule.recurse true` in the cloud
  repo's setup notes.
- **The extension points drift into a plugin framework.** Add one only when the cloud
  needs a different behaviour. The table above is the complete list today: about ten points.
