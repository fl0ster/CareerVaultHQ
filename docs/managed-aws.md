# Pica as a managed service on AWS

Pica is self-hosted today: Docker on a Raspberry Pi, with the user's own OpenRouter key. The
managed service is the same app hosted for people who don't want to run Docker or get an API
key. For now it is free: the operator pays for the AI. It is built so that:

- it costs almost nothing while nobody uses it (about $5 a month on AWS);
- no single user, and no flood of sign-ups, can run up an unbounded bill;
- no user can ever see another user's data or files;
- payments can be added later without reworking it.

Everything managed-only switches on with `MULTITENANT=true`. A self-hosted install behaves
exactly as before: it runs the scheduler, has no limits, and shows the classic magpie.

- [How the cost is bounded](#how-the-cost-is-bounded)
- [Work happens while you visit](#work-happens-while-you-visit)
- [The forager magpie](#the-forager-magpie)
- [On AWS: a near-free serverless setup](#on-aws-a-near-free-serverless-setup)
- [Files: each tenant sees only its own](#files-each-tenant-sees-only-its-own)
- [The scraper: its own service, page and admin](#the-scraper-its-own-service-page-and-admin)
- [Observability](#observability)
- [Runbook](#runbook)
- [Backups and restore](#backups-and-restore)
- [Security](#security)
- [Later: payments](#later-payments)
- [Before a public launch](#before-a-public-launch)

## How the cost is bounded

Every layer below has to fail before the bill can grow.

| # | Layer | Setting (default) | What it bounds |
|---|---|---|---|
| 1 | **Daily scoring cap**: per account, newest first, only jobs parsed in the last few days | `EVALUATION_DAILY_CAP=150`, `EVALUATION_MAX_AGE_DAYS=3` | Background scoring: at most 150 × ~$0.0003 ≈ $0.05 a day, ≈ $1.35 a month. Coming back after a week scores today's 150 newest jobs, not the week's backlog. |
| 2 | **Monthly AI allowance** per account, checked before every OpenRouter call | `LLM_MONTHLY_LIMIT_USD=3.50` | Everything one account can spend: scoring, CVs, Gmail, the journal. Scoring alone can't use it up, which leaves ≥ $2.15 for CVs. Over the allowance, routes answer 429 and scoring pauses until the 1st (UTC). |
| 3 | **Account cap and invite code** | `MAX_TENANTS=25`, `SIGNUP_INVITE_CODE` | The number of allowances: 25 × $3.50 = $87.50 a month. |
| 4 | **Hard stop at OpenRouter**: two keys with monthly limits, prepaid credits, no auto top-up | app key $90, scraper key $10 | Everything, even a bug in layers 1–3: **$100 a month**. A refused key aborts the run instead of retrying each job. |
| 5 | **Nothing runs without a visit** | (managed: no scheduler) | An account that stops coming costs nothing: no syncs, no scoring, no Gmail checks. |
| 6 | **AWS Budgets** | `monthly_budget_usd=15` | The infrastructure: e-mails at 80% (actual) and 100% (forecast). |

The `unlimited` plan (`python -m app.services.tenants set-plan <user> unlimited`) lifts layer 2
for one account, e.g. your own. User-initiated scoring (adding a job by hand, rescoring) is not
capped by layer 1, but layer 2 still applies.

**AI cost per active user and month** (defaults: gpt-4o-mini at $0.15 / $0.60 per million
tokens, Jev at about $0.04 per million input tokens):

| Work | Cost |
|---|---|
| Scoring | at most ~$1.35 (layer 1) |
| One tailored CV | ~$0.02–0.05 |
| Everything else (parsing a pasted job, Gmail, the journal) | under $0.30 |
| **Typical total** | **$1–3** |

The KPI `LlmCostPerActiveUserUsd` measures the real figure once people use it: the basis for a
price.

## Work happens while you visit

The self-hosted scheduler ticks every tenant every 30 s. In the managed service it does not
run (`docker-compose.managed.yml` never starts it, and `app.scheduler.scheduler` exits). The
app asks for work instead:

- `POST /api/activity` is sent when Pica opens, when the tab comes back into view (at most once
  a minute) and every 5 minutes while it stays visible (`frontend/src/activity/useActivity.ts`).
- `app.scheduler.visit.run_due` queues what is due for that account. It reuses the scheduler's
  own classes, each throttled by a mark per account and task in Postgres
  (`app/services/marks.py`, `visit:<tenant>:<task>` until `<interval>` has passed), so the
  throttle holds across processes, functions and restarts.
- A tab left open but untouched for 10 minutes stops asking, and stops polling the queue and
  the job lists (`frontend/src/shell/useIdle.ts`). The database can then pause. Any key, click
  or scroll resumes them.

| Task | When a visit queues it |
|---|---|
| Feed sync | every `FEED_SYNC_INTERVAL_SECONDS` (15 min). It queues one capped scoring run for what it brings. |
| Catch-up scoring | every `EVALUATE_INTERVAL_SECONDS`, between feed syncs; not once today's cap or the allowance is used up |
| Gmail check | when its own plan (`gmail_monitor_settings.next_run_at`) says so, looked at once a minute |
| Cleanup | daily |

Each visit is also counted in `activity_days` (account, day, sessions 30 min apart) for the KPIs.
`GET /api/activity` returns today's summary without counting a visit.

## The forager magpie

On a Pi, the magpie in the top bar shows the shared RQ queue. That means little to one user
among many, so the managed service has a **personal forager** instead
(`frontend/src/mascot/ForagerMascot.tsx`). It is still the brand's bird, telling what it does
*for you*:

| Mood | Pill |
|---|---|
| `working` | your own running job: "Looking for new jobs", "Scoring new jobs", "Writing your CV" |
| `queued` | "In line · 3 jobs ahead of you" (the new `ahead` of `GET /api/queue`) |
| `celebrate` | once your work drains: "Found 12 new today · 3 strong matches" |
| resting | "Done for today": today's scoring cap reached, or "Resting until 1 January" once the allowance is used up. The pill shows `idle`, because the sunbed doesn't read at 40px; the panel shows the `weekend` sunbed. |
| `idle` | "All caught up · Next check in 9 min" |
| `error` | the worker can't be reached |

Its panel shows **Today** (jobs scored of the cap, new jobs, strong matches linking to Jobs,
the next check), **Your jobs** (running and waiting, and your place in line) and the **AI
allowance** (used of the month's limit, linking to Cost). The Cost page shows the allowance
too.

## On AWS: a near-free serverless setup

`deploy/aws` runs Pica for a handful of people at almost no cost while nobody uses it. Nothing
runs, and nothing is billed by the hour, until someone opens Pica or the scraper's schedule
fires.

```
browser ─HTTPS─ CloudFront ─── /assets/* cached at the edge
                    │  adds x-origin-verify (secret) and x-viewer-ip
                    └─ Lambda api (Function URL) ── the app: FastAPI + the frontend
                          ├─ Aurora PostgreSQL 16, Serverless v2: 0 ACU, pauses after 5 idle min
                          ├─ S3 files ── only through the role "files", one tenant at a time
                          └─ SQS jobs ──> Lambda worker: one background job per message (2 at once)
Lambda admin (no trigger): bootstrap, migrate, kpis, tenants      (aws lambda invoke)
browser ─HTTPS─ Lambda scraper-api (Function URL): the feed (/v1) and the config page (/)
EventBridge Scheduler, every 6 h ──> Lambda scraper-tick: a scrape pass
SSM Parameter Store (secrets) · SNS e-mail · error alarms · AWS Budgets
```

- **The same images.** The deploy workflow wraps CI's app and scraper images in the [Lambda
  Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter) (`deploy/aws/lambda.Dockerfile`),
  which runs their own web servers. Events that aren't HTTP requests reach the app as
  `POST /_lambda/event`: SQS messages for the worker, actions for the admin function, and the
  schedule for the scraper. Only functions without a URL register that route.
- **No Redis.** Background jobs are rows in Postgres (`background_jobs`, under row-level security)
  plus one SQS message each (`app/lambda_jobs.py`): `get_queue()` returns this queue when
  `JOB_QUEUE_URL` is set, and RQ otherwise. Throttles and rate limits are Postgres marks
  (`app/services/marks.py`) in every install.
- **The database** is one Aurora cluster with two databases, `careervault` (the app, row-level
  security) and `scraper`, each owned by an ordinary role of its own. The functions connect
  without a pool (`DATABASE_NULL_POOL`), so no idle connection keeps it awake.
- **No VPC for the functions**, so there is no NAT gateway to pay for. They reach the database at
  its public endpoint, over TLS only.

**What it costs** (approximate, eu-central-1):

| Item | A month | Note |
|---|---|---|
| Aurora's public IPv4 address | $3.65 | the price of a database the functions reach without a VPC |
| Aurora storage and I/O | ~$0.30 | backups within the 7 days are free up to the database's size |
| The master password in Secrets Manager | $0.40 | managed by RDS |
| Scrape passes waking the database | ~$1 | 4 a day × ~10 min × 0.5 ACU; `scrape_schedule` |
| ECR, the last 3 images of each | ~$0.15 | |
| Lambda, SQS, CloudFront, S3, STS, SSM, logs, SNS, the scheduler, alarms, budget | $0 | within the always-free tiers |
| **Idle** | **≈ $5** | plus $0.50 for a Route 53 zone, with a domain of your own |
| **In use** | **+ ≈ $0.07 an hour** | the database awake at 0.5 ACU, while someone has Pica open and 5 min after |

Lambda's free tier covers about 55 hours of the worker's jobs a month (2 GB) and well over a
million requests. The AI bill is bounded separately, by the guardrails above.

**The limits of this setup**, fine for a few friends:

| Limit | Why |
|---|---|
| The first request after a quiet spell takes 15–25 s | the database resumes (~15 s) and the function starts |
| Uploads up to 4 MB | a Function URL takes 6 MB, base64 included (`CV_IMPORT_MAX_UPLOAD_BYTES`) |
| Two background jobs at a time, for everyone | `worker_concurrency`: the rest wait their turn in SQS |
| A job runs at most 14 minutes | Lambda stops at 15; scoring stops in time and the next visit continues it |
| A request answers within 60 s | CloudFront's origin timeout; long work is a background job anyway |
| The database has a public endpoint | TLS only, long random passwords, and the app's role is neither a superuser nor `BYPASSRLS` |
| The scraper has only its built-in sources | there is no drop-in sources folder on Lambda |

### What `deploy/aws` contains

| Path | What |
|---|---|
| `lambda.Dockerfile` | CI's image plus the Lambda Web Adapter and boto3, for arm64. |
| `terraform/network.tf` | A VPC with two public subnets, only for Aurora's subnet group, and its security group. |
| `terraform/aurora.tf` | Aurora PostgreSQL 16 Serverless v2: 0–2 ACU, pauses after 5 minutes, TLS only, encrypted, 7 days of point-in-time recovery, deletion protection. |
| `terraform/lambda.tf` | The five functions, their roles (each with only what it uses), the two Function URLs, the SQS queue and its dead-letter queue, the scrape schedule, and logs kept 7 days. |
| `terraform/files.tf` | The files bucket and the per-tenant role ([below](#files-each-tenant-sees-only-its-own)). |
| `terraform/cloudfront.tf` | HTTPS, the cached assets, the origin header, the viewer's IP, and an optional domain of your own. |
| `terraform/ecr.tf` | The two image repositories. |
| `terraform/monitoring.tf` | The e-mail topic, the alarms and the budget. |
| `terraform/github.tf` | An optional OIDC role for the deploy workflow. |

Terraform and OpenTofu both work. `.github/workflows/deploy-aws.yml` deploys.

### How it grows

The same code runs on bigger infrastructure without changes:

| When | Change | ≈ AWS a month |
|---|---|---|
| Pica open most of the day | A minimum of 0.5 ACU (`min_capacity` in `aurora.tf`) ends the pauses and the slow first request. | ~$50 |
| More jobs than two at a time can take | Raise `worker_concurrency`. | per use |
| ~25–150 users, or once people pay | The functions move into the VPC with RDS Proxy, so the database loses its public endpoint, or the app moves to ECS Fargate with RQ and ElastiCache. Each tenant's files are already on S3. | ~$100–200 |

Also for later: one shared postings table instead of each tenant's copy of the feed, once
storage or sync time matters.

## Files: each tenant sees only its own

Uploads and generated files (CVs, LaTeX builds and uploads, CV imports) live in one S3 bucket
(`app/storage.py`). Self-hosted installs keep them on disk, as before.

No tenant can read another tenant's files. Each layer below holds on its own, even if the one
before it had a bug:

1. **The database first.** Every file route loads the file's row (the CV, the LaTeX job, the
   import) under row-level security. Another tenant's id is a 404 before storage is touched.
2. **Keys from the session, never from the request.** Every key is
   `<kind>/<signed-in tenant>/<path>`. `S3Storage.key` builds it from the tenant context and
   refuses any path outside the app's own folders.
3. **IAM per tenant.** The functions themselves have no S3 permissions. They assume the role
   `files` with the session tag `tenant=<id>`. That role may only read and write
   `<kind>/${aws:PrincipalTag/tenant}/*`, so S3 itself refuses another tenant's key. Its
   credentials are cached per tenant for at most 15 minutes. A tenant id that isn't a valid
   tag is refused.
4. **The bucket.** It is private (all four Block Public Access settings, no ACLs), encrypted,
   and refuses anything without TLS. Its policy denies object access to everyone but the
   `files` role, including the operator.
5. **No links, no leftovers.** There are no presigned or public URLs: downloads stream through
   the app after step 1. Work happens in `/tmp` and is deleted as soon as it is uploaded, so a
   function reused for another tenant keeps nothing behind.

LaTeX uploads and builds expire after 2 days, CV imports after one (they are deleted as soon
as they are parsed). Generated CVs stay until their CV is deleted.

## The scraper: its own service, page and admin

The scraper keeps its own database (`scraper`), its own functions and its own URL
(`tofu output scraper_url`). Pica reads the feed (`/v1`) with `SCRAPER_TOKEN`.

- **Scrape passes** run on the schedule (`scrape_schedule`, every 6 hours by default): each one
  invokes `scraper-tick`, which scrapes what is due within 10 minutes. "Run now" on the config
  page invokes it at once. Two passes never overlap (a Postgres advisory lock).
- **The config page** is at the scraper's URL. Its admin accounts belong to the scraper alone:
  they have nothing to do with Pica's accounts. Passwords are never sent in; an account is
  created, or its password reset, by asking the scraper for a new random one (the runbook).
  A session lasts 12 hours. Ten wrong passwords for a username lock it for 10 minutes.
- **Settings** editable on the page: the default interval, the jitter, how long jobs are kept,
  whether "Run now" is allowed, and the enrichment models. Each shows where its value comes
  from (default, environment or the page) and can be reset. Sources can be switched on and
  off and given their own intervals, as before. Secrets and what the deployment sets (the
  database, tokens, the schedule) stay read-only.

[scraper/README.md](../scraper/README.md) has the details.

## Observability

Only what is free.

**Errors**
- [Sentry](https://sentry.io), optional, on its free plan (EU region): unhandled exceptions in
  requests and jobs, and every log line at ERROR (`app/observability.py`). No personal data
  is sent: no request bodies, cookies, auth headers, query strings, local variables or job
  arguments. Tenants are tagged by a hash.
- Browser errors go to `POST /api/client-errors` (signed in, rate-limited, cut to 4 KB), which
  logs them at ERROR. From there they reach Sentry and the logs, with no tracking script.
- Each function's log group, `/aws/lambda/pica-prod-<function>`, is kept 7 days.

**Alarms**, by e-mail:

| Alarm | When |
|---|---|
| `pica-prod-api-errors`, `-worker-errors`, `-scraper-tick-errors` | the function crashed or timed out in the last hour (an error the app answered is not one) |
| `pica-prod-dead-jobs` | a job's message could not be handled three times and went to `pica-prod-jobs-dead` |
| The budget | 80% of `monthly_budget_usd` spent, or 100% forecast |

In Sentry, add two alert rules: "a new issue is created" and "an issue is seen more than 20
times in an hour", both by e-mail.

**KPIs** come from Pica's own tables, on demand (`{"action": "kpis"}`, below). There are no
third-party analytics, and no CloudWatch metrics or dashboard: they would cost more than the
rest together.

| Group | KPIs |
|---|---|
| Accounts | accounts, places left, sign-ups in the last 24 h and 7 days |
| Activation | % of accounts with a career entry and a name |
| Engagement | daily, weekly and monthly active users, DAU/MAU |
| Retention | week-1 retention of the sign-ups 7–13 days ago |
| Output, last 24 h | jobs scored, CVs generated, applications |
| AI cost | last 24 h, this month, this month per monthly active user |
| Limits | accounts at today's cap, accounts out of allowance |
| Queue | depth, oldest waiting job, failed jobs |
| OpenRouter | failed calls, % |

## Runbook

### 1. OpenRouter

1. Buy credits (prepaid), with auto top-up **off**.
2. Create two keys under Settings → API Keys:
   - `pica-app`, with a credit limit of **$90**, reset **monthly**;
   - `pica-scraper`, with **$10**, monthly.
3. Under Settings → Privacy, turn off providers that train on inputs, and prefer zero data
   retention.

### 2. Sentry (optional)

Create an organisation in the **EU** region, then a Python project. Copy its DSN and add the
two alert rules above.

### 3. AWS

You need the AWS CLI signed in to the account, Docker with buildx, and Terraform or OpenTofu.
The commands use the defaults: region `eu-central-1`, names `pica-prod-*`.

```sh
cd deploy/aws/terraform
cp terraform.tfvars.example terraform.tfvars   # alert_email; optional domain, github_repository
tofu init                                       # or terraform
```

1. **The image repositories first.** A function can only be created from an image:

   ```sh
   tofu apply -target=aws_ecr_repository.main -target=aws_iam_role_policy.github_deploy
   ```

2. **Push the images.** From GitHub: set `AWS_REGION` and `AWS_DEPLOY_ROLE_ARN`
   (`tofu output github_deploy_role_arn`) as variables of the repository's `production`
   environment, then run **Deploy to AWS** (Actions tab) with the image tag to deploy. With no
   functions yet, it stops after pushing. Or by hand (log in to `ghcr.io` first if the images are
   private):

   ```sh
   REGISTRY=$(aws sts get-caller-identity --query Account --output text).dkr.ecr.eu-central-1.amazonaws.com
   aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
   for image in app scraper; do
     base=ghcr.io/fl0ster/careervaulthq$([ "$image" = scraper ] && echo -scraper):main
     docker buildx build --platform linux/arm64 --provenance=false --push \
       -f ../lambda.Dockerfile --build-arg BASE="$base" -t "$REGISTRY/pica-prod-$image:live" ..
   done
   ```

3. **The secrets.** They are written with the CLI, so they never enter Terraform's state.
   `read -s` keeps them out of your shell history:

   ```sh
   put() { aws ssm put-parameter --type SecureString --overwrite --name "/pica/prod/$1" --value "$2" >/dev/null; }
   read -rsp 'App OpenRouter key: ' v && put app/OPENROUTER_API_KEY "$v"; echo
   read -rsp 'Scraper OpenRouter key: ' v && put scraper/SCRAPER_OPENROUTER_API_KEY "$v"; echo
   read -rsp 'Invite code (or NONE for open sign-up): ' v && put app/SIGNUP_INVITE_CODE "$v"; echo
   read -rsp 'Sentry DSN (or NONE): ' v && put app/SENTRY_DSN "$v"; echo
   put app/APP_DB_PASSWORD "$(openssl rand -hex 32)"
   put scraper/SCRAPER_DB_PASSWORD "$(openssl rand -hex 32)"
   put shared/SCRAPER_TOKEN "$(openssl rand -hex 32)"
   ```

   `tofu output secrets_to_set` lists them all.

4. **Everything else:** `tofu apply`. Aurora takes about 10 minutes, CloudFront a few more.
5. **Confirm the SNS e-mail.** Without it, no alarm reaches you.
6. **Create the databases.** Run **Deploy to AWS** again, or by hand:

   ```sh
   fn() { aws lambda invoke --function-name "pica-prod-$1" --cli-binary-format raw-in-base64-out \
            --cli-read-timeout 310 --payload "$2" /tmp/pica-out.json >/dev/null && cat /tmp/pica-out.json; echo; }
   fn admin '{"action": "bootstrap"}'   # the roles careervault and scraper, and their databases
   fn admin '{"action": "migrate"}'
   ```

7. **The scraper's admin account:**

   ```sh
   fn scraper-tick '{"action": "admin-reset-password", "username": "admin"}'
   ```

   It answers with a new password, once. Open `tofu output -raw scraper_url`, sign in, switch
   on the sources you want, and press "Run now" for a first pass.
8. **Your own account.** Open `tofu output -raw url`, sign up with the invite code, then lift
   your own allowance:

   ```sh
   fn admin '{"action": "tenants", "args": ["set-plan", "<your username>", "unlimited"]}'
   ```

### Everyday operation

`fn` is the function from step 6.

| Task | How |
|---|---|
| Deploy, or roll back | **Deploy to AWS** with the image tag (`main`, a version, `sha-<commit>`). It migrates too. |
| Change a guardrail or the schedule | the variable in `terraform.tfvars`, then `tofu apply` |
| Rotate the invite code or a key | `put` it again, then `fresh api worker admin` (below): functions read their secrets when they start |
| Rotate a database password | `put` it, `fn admin '{"action": "bootstrap"}'`, then `fresh` the functions that use it |
| List accounts | `fn admin '{"action": "tenants", "args": ["list"]}'` |
| Lift an account's allowance | `fn admin '{"action": "tenants", "args": ["set-plan", "<user>", "unlimited"]}'` |
| The KPI report | `fn admin '{"action": "kpis"}' \| jq -r .report` |
| A scraper admin, new or locked out | `fn scraper-tick '{"action": "admin-reset-password", "username": "<name>"}'` |
| Failed jobs | the `pica-prod-jobs-dead` queue in the SQS console; the log group of `pica-prod-worker` |
| Logs | CloudWatch, `/aws/lambda/pica-prod-<function>` |
| Empty the files bucket | remove the statement `OnlyTheTenantRole` from the bucket policy (the S3 console), then `aws s3 rm s3://$(tofu output -raw files_bucket) --recursive` |

`fresh` makes functions start afresh, so they read their secrets again:

```sh
fresh() { for f in "$@"; do aws lambda update-function-configuration --function-name "pica-prod-$f" \
            --description "refreshed $(date -u +%FT%TZ)" >/dev/null; done; }
```

**Taking it all down:** empty the files bucket (above) and the two ECR repositories, set
`deletion_protection = false` in `aurora.tf` and `tofu apply`, then `tofu destroy`. It leaves a
final snapshot of the database, `pica-prod-final`.

### Launch-day checklist

- [ ] `tofu output -raw url` opens Pica: the first time, after up to ~25 s.
- [ ] Sign-up works with the invite code, and `tenants list` shows the account.
- [ ] The scraper's page shows a successful run, and Pica's Jobs page fills after a feed sync.
- [ ] A CV generates and downloads. Its download URL answers 404 for another account.
- [ ] No alarm e-mails. The next day, Cost Explorer shows cents, and the cluster's
      `ServerlessDatabaseCapacity` drops to 0 when nobody uses Pica.
- [ ] OpenRouter's activity page agrees with Pica's Cost page.

## Backups and restore

- **The databases** (Pica's and the scraper's, one cluster): Aurora's continuous backups, with
  point-in-time recovery for the last 7 days. They are free up to the size of the database.
- **Files**: the bucket is neither versioned nor backed up. LaTeX files and imports are
  temporary; a lost CV can be generated again.

**To restore the databases to a point in time:**

1. In the RDS console, on `pica-prod`: Actions → Restore to point in time. Keep Serverless v2
   (0–2 ACU), the subnet group `pica-prod`, the security group `pica-prod-db` and public
   access. Name it `pica-prod-restored`, and add a `db.serverless` instance.
2. Rename the old cluster and its instance (`pica-prod-old`, `pica-prod-old-1`), then the
   restored ones (`pica-prod`, `pica-prod-1`), applying immediately. Endpoints follow the
   names, so the functions reach the restored database without a change.
3. `tofu apply` puts back what the restore left out, such as the parameter group and the
   managed master password.
4. Once you are happy, turn off deletion protection on `pica-prod-old` and delete it.

## Security

- **Network**: only the app (behind CloudFront) and the scraper have URLs. The app answers 403
  to a request without CloudFront's secret header. The worker, admin and tick functions have
  no URL. The database accepts TLS only (`rds.force_ssl`), from `db_allowed_cidrs`.
- **Secrets**: SSM SecureStrings, written with the CLI, never in Terraform's state or the repo.
  Each function reads only its own paths: the app never sees the scraper's key, nor the
  scraper the app's. The master password is kept by RDS in Secrets Manager, and only the
  admin function can read it. `pdflatex` runs without the function's secrets in its
  environment.
- **Least privilege**: each function has a role of its own with only what it uses. The deploy
  role can push the two images, update the five functions and invoke the admin one.
- **Data at rest**: the database, the bucket and the queue are encrypted.
- **Isolation**: Postgres row-level security per tenant, and the app refuses to connect as a
  role that bypasses it. Files: the five layers [above](#files-each-tenant-sees-only-its-own).
  The scraper's admin accounts are separate from Pica's.
- **Abuse**: sign-up needs the invite code and stops at `MAX_TENANTS`. Sign-in (10 a minute),
  sign-up (5 an hour) and error reports (20 a minute) are rate-limited per IP: the address
  CloudFront saw, which a client cannot set.
- **Logs**: no request bodies or headers. Sentry gets no personal data. Logs are kept 7 days.

## Later: payments

- `tenants.plan` exists (`free`, `unlimited`). A paid plan is one more entry in
  `app/services/llm_budget.py`: its name and allowance.
- **Stripe Checkout** creates the subscription. A webhook (a new route, signature-checked) sets
  `tenants.plan` on `checkout.session.completed` and back on `customer.subscription.deleted`.
- `llm_budget.period()` is the one place to change for billing-anniversary periods instead of
  calendar months.
- Price from `LlmCostPerActiveUserUsd` plus the infrastructure: about $5 a month, plus ~$0.07 for
  each hour the database is awake.

## Before a public launch

The invite-only beta can go without these. A public launch can't:

- password reset by e-mail (today the operator resets passwords);
- account deletion and data export on request (GDPR);
- a privacy policy and terms; data processing agreements with AWS, OpenRouter and Sentry;
- OpenRouter's no-training and zero-retention settings verified;
- a status page, or at least a known place to announce outages.

## Behaviour changes for self-hosted installs

One change applies to every install. OpenRouter refusing the key itself (401, 402 or 403 for a
key limit) now **stops the run** at the first call. Before, each job used up its three
attempts. The job is retried on the next run, as before.
