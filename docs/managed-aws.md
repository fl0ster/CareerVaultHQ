# Pica as a managed service on AWS

Pica is self-hosted today: Docker on a Raspberry Pi, with the user's own OpenRouter key. The
managed service is the same app hosted for people who don't want to run Docker or get an API
key. For now it is free: the operator pays for the AI. It is built so that:

- no single user, and no flood of sign-ups, can run up an unbounded bill;
- payments can be added later without reworking it;
- it starts cheap for a handful of users and grows in stages.

Everything managed-only switches on with `MULTITENANT=true`. A self-hosted install behaves
exactly as before: it runs the scheduler, has no limits, and shows the classic magpie.

- [How the cost is bounded](#how-the-cost-is-bounded)
- [Work happens while you visit](#work-happens-while-you-visit)
- [The forager magpie](#the-forager-magpie)
- [AWS, stage by stage](#aws-stage-by-stage)
- [Observability](#observability)
- [Runbook](#runbook)
- [Launch-day checklist](#launch-day-checklist)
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
| 6 | **AWS Budgets** | `monthly_budget_usd=60` | The infrastructure: e-mails at 80% (actual) and 100% (forecast). |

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
  own classes, each throttled by a Redis key per account and task
  (`SET visit:<tenant>:<task> NX EX <interval>`), so the throttle holds across processes and
  restarts.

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

## AWS, stage by stage

Prices are approximate on-demand rates for eu-central-1: check them in the AWS Pricing
Calculator. Every stage runs the same images.

| Stage | When | Shape | ≈ AWS a month |
|---|---|---|---|
| **1 (`deploy/aws`)** | up to ~25 users | One Graviton `t4g.medium` running the compose stack: Caddy (HTTPS), the app, 3 workers, the scraper, Redis, Postgres. Encrypted data volume, Elastic IP, nightly `pg_dump` to S3 plus daily EBS snapshots, secrets in SSM Parameter Store, Session Manager instead of SSH, CloudWatch logs and alarms, a Route 53 health check, AWS Budgets. | instance ~$28, disks and snapshots ~$7, IPv4 ~$4, CloudWatch ~$12, the rest ~$2: **≈ $53** (≈ $45 with a 1-year Savings Plan) |
| 2 | ~25–150 users, or once people pay | Postgres moves to RDS (`db.t4g.small`, point-in-time recovery; only `DATABASE_URL` changes). A bigger host or a second worker host. The RQ queue splits into interactive and background, and `GET /api/queue` gets a per-tenant index (today it reads the whole queue on every poll). | ~$100–120 |
| 3 | 150+ users, or high availability | ECS Fargate on ARM: the web tier behind an ALB with WAF, autoscaled; workers autoscaled on queue depth; one scraper task. RDS Multi-AZ, ElastiCache, `/data` on EFS (no code change) or moved to S3. No NAT gateway: public subnets, or VPC endpoints. | ~$200–260 |

Also for later: one shared postings table instead of each tenant's copy of the feed, once
storage or sync time matters.

### What `deploy/aws` contains

| Path | What |
|---|---|
| `compose.aws.yml` | The third compose file: Caddy, CloudWatch logging, health checks, memory limits, 3 workers, the scraper on its own key and on localhost only. |
| `Caddyfile` | HTTPS for `$DOMAIN`, HSTS, and a JSON access log with masked client addresses and no headers. |
| `host/pica-deploy.sh` | Fetches the compose files from S3, writes `.env` from SSM, pulls, restarts, waits for health. |
| `host/pica-backup.sh` | Nightly `pg_dump` to S3, then the `BackupSucceeded` metric. |
| `host/pica-metrics.sh` | Hourly: the KPI snapshot to CloudWatch. |
| `host/pica-watchdog.sh` | Every 5 min: the count of stopped or unhealthy containers. |
| `host/pica-digest.sh` | Weekly: the KPI report by e-mail. |
| `terraform/` | The VPC, the host and its data volume, IAM, the bucket, snapshots, config parameters, logs, alarms, the uptime check, the budget, the dashboard, and optional DNS and GitHub deploy role. Works with Terraform and OpenTofu. |

## Observability

**Errors and crashes**
- [Sentry](https://sentry.io), EU region, free tier: unhandled exceptions in API requests and RQ
  jobs, and every log line at ERROR (`app/observability.py`). The release is the image's git SHA.
- No personal data is sent: no request bodies, cookies, auth headers, query strings, local
  variables or job arguments. Tenants are tagged by a hash.
- Browser errors go to `POST /api/client-errors` (signed in, rate-limited, cut to 4 KB), which
  logs them at ERROR. From there they reach Sentry and CloudWatch, with no tracking script.
- Docker health checks on every container, and a watchdog metric of unhealthy ones.

**Uptime**: a Route 53 HTTPS check of `/api/health/ready` every 30 s. It answers 200 only when
the database, Redis and at least one worker are up.

**KPIs** come from Pica's own tables (`python -m app.services.kpis report`). There are no
third-party analytics.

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

They are pushed to CloudWatch hourly (namespace `Pica`), shown on the dashboard, and e-mailed
every Monday.

**Alarms**, by e-mail:

| Area | Alarm |
|---|---|
| Uptime | the ready check fails for 3 minutes |
| Errors | more than 5 HTTP 5xx in 5 min; 5+ ERROR log lines in 5 min; more than 10 failed jobs |
| Speed | requests over 2 s on average for 15 min; the oldest waiting job over 15 min |
| Host | a container down or unhealthy for 10 min; memory over 90%; a disk over 80%; CPU credits low; EC2 status check failed (also recovers the instance) |
| Backups | no successful backup for 26 h |
| Spend | this month's AI spend over 80% of the OpenRouter key's limit; the AWS budget |

Sentry's own alerts: add "a new issue is created" and "an issue is seen more than 20 times in
an hour", both by e-mail.

## Runbook

### 1. OpenRouter

1. Buy credits (prepaid), with auto top-up **off**.
2. Create two keys under Settings → API Keys:
   - `pica-app`, with a credit limit of **$90**, reset **monthly**;
   - `pica-scraper`, with **$10**, monthly.
3. Under Settings → Privacy, turn off providers that train on inputs, and prefer zero data
   retention.

### 2. Sentry (optional, recommended)

Create an organisation in the **EU** region, then a Python project. Copy its DSN and add the
two alert rules above.

### 3. AWS

```sh
cd deploy/aws/terraform
cp terraform.tfvars.example terraform.tfvars   # domain, alert_email, optional zone and repo
tofu init
tofu apply                                      # or terraform
```

Then:

1. **Confirm the two SNS e-mails**, one from eu-central-1 and one from us-east-1. Without them
   no alarm reaches you.
2. **Point the domain** at the `public_ip` output, unless you gave `route53_zone_id`.
3. **Create the secrets** (`tofu output secrets_to_set`). They are written with the CLI so they
   never enter Terraform's state. `read -s` keeps them out of your shell history:

   ```sh
   P=/pica/prod/secrets
   put() { aws ssm put-parameter --type SecureString --overwrite --name "$P/$1" --value "$2" >/dev/null; }
   read -rsp 'App OpenRouter key: ' v && put OPENROUTER_API_KEY "$v"; echo
   read -rsp 'Scraper OpenRouter key: ' v && put SCRAPER_OPENROUTER_API_KEY "$v"; echo
   for n in POSTGRES_PASSWORD APP_DB_PASSWORD SCRAPER_ADMIN_TOKEN; do put "$n" "$(openssl rand -hex 32)"; done
   read -rsp 'Invite code (or NONE for open sign-up): ' v && put SIGNUP_INVITE_CODE "$v"; echo
   read -rsp 'Sentry DSN (or NONE): ' v && put SENTRY_DSN "$v"; echo
   ```

4. **Deploy.** The first boot ran `pica-deploy` and stopped at the missing secrets. Run it again:

   ```sh
   aws ssm start-session --target "$(tofu output -raw instance_id)"
   sudo pica-deploy
   ```

   Or use the **Deploy to AWS** workflow (Actions tab). It needs `github_repository` in your
   tfvars, and these variables in the repository's `production` environment: `AWS_REGION`,
   `AWS_DEPLOY_ROLE_ARN` (the `github_deploy_role_arn` output) and `PICA_INSTANCE_ID`.
5. Check `https://<domain>/api/health/ready`, then sign up with the invite code and set your
   own plan to unlimited (below).

### Everyday operation

The host shell is `aws ssm start-session --target <instance_id>`.

| Task | How |
|---|---|
| Deploy what `main` published | the Deploy to AWS workflow, or `sudo pica-deploy` on the host |
| Pin a release | `image = "ghcr.io/fl0ster/careervaulthq:sha-<commit>"` in tfvars, `tofu apply`, deploy |
| Change a guardrail | the variable in tfvars, `tofu apply`, deploy |
| Rotate the invite code or a key | `aws ssm put-parameter --overwrite ...`, deploy |
| List accounts | `sudo docker exec careervaulthq python -m app.services.tenants list` |
| Lift an account's allowance | `sudo docker exec careervaulthq python -m app.services.tenants set-plan <user> unlimited` |
| The KPI report now | `sudo docker exec careervaulthq python -m app.services.kpis report` |
| Logs | CloudWatch log group `/pica/prod`, one stream per container |
| The scraper's config page | `aws ssm start-session --target <id> --document-name AWS-StartPortForwardingSession --parameters portNumber=8100,localPortNumber=8100`, then http://localhost:8100 with `SCRAPER_ADMIN_TOKEN` |

Changes to the compose files or host scripts reach the host with `tofu apply` (which uploads
them to S3) and then a deploy.

## Launch-day checklist

Open the CloudWatch dashboard (`tofu output dashboard_url`) and Sentry. A healthy launch looks
like this:

- [ ] **Errors**: `Http5xx` 0, `ErrorLines` near 0, `UnhealthyContainers` 0, no new Sentry issues.
- [ ] **Speed**: `RequestSeconds` average under 0.5 s; `OldestQueuedJobSeconds` under a minute.
- [ ] **Host**: memory under 75%, CPU credit balance steady or rising, disks under 50%.
- [ ] **Sign-ups**: `Signups24h` rising, `SignupSlotsLeft` not at 0 before you meant it to be.
- [ ] **Activation**: `ActivatedPercent` climbing over the first days. Low means onboarding needs work.
- [ ] **Spend**: `LlmCost24hUsd` under ~$0.10 per active user; nobody in `TenantsOutOfAllowance` on day one.
- [ ] **OpenRouter**: the activity page agrees with `LlmCostMonthUsd`; credits remain.
- [ ] **Backups**: the next morning, a dump under `s3://<bucket>/pg/` and no backup alarm.

## Backups and restore

- **What**: a nightly `pg_dump` to S3, kept 35 days, and daily snapshots of the data volume
  (the database files, uploads, generated CVs), kept 7.
- **RPO** 24 hours. **RTO** about 30 minutes.

**The database from a dump**

```sh
cd /srv/pica/app
sudo docker compose stop careervaulthq worker caddy
aws s3 ls s3://<bucket>/pg/      # pick a dump
aws s3 cp s3://<bucket>/pg/<dump> - | sudo docker compose exec -T postgres \
  pg_restore --username postgres --dbname careervault --clean --if-exists --no-owner --role careervault
sudo pica-deploy
```

**The whole data volume from a snapshot** (e.g. a lost volume):

1. Create a volume from the snapshot in the host's availability zone, tagged
   `Snapshot=pica-prod-daily`.
2. Stop the instance. Detach the old volume and attach the new one as `/dev/sdf`. Start it.
3. Tell Terraform:
   `tofu state rm aws_ebs_volume.data && tofu import aws_ebs_volume.data <new volume id>`.

A lost instance needs nothing restored: `tofu apply -replace=aws_instance.app` builds a new
one, which mounts the same data volume and deploys.

## Security

- **Network**: only 80 and 443 are open; there is no SSH (Session Manager instead). IMDSv2 is
  required with a hop limit of 1, so containers can't take the instance's credentials.
- **Secrets**: SSM SecureStrings, written with the CLI, never in Terraform state or the repo.
  The `.env` on the host is readable by root only.
- **Data at rest**: encrypted volumes, snapshots and bucket. The bucket blocks public access.
- **Isolation**: Postgres row-level security per tenant, and the app refuses to connect as a role
  that bypasses it.
- **Abuse**: sign-up needs the invite code and stops at `MAX_TENANTS`. Sign-in (10 a minute),
  sign-up (5 an hour) and error reports (20 a minute) are rate-limited per IP.
- **Logs**: Caddy keeps no headers and masks client addresses to their /16. Sentry gets no
  personal data. Logs are kept 14 days.

## Later: payments

- `tenants.plan` exists (`free`, `unlimited`). A paid plan is one more entry in
  `app/services/llm_budget.py`: its name and allowance.
- **Stripe Checkout** creates the subscription. A webhook (a new route, signature-checked) sets
  `tenants.plan` on `checkout.session.completed` and back on `customer.subscription.deleted`.
- `llm_budget.period()` is the one place to change for billing-anniversary periods instead of
  calendar months.
- Price from `LlmCostPerActiveUserUsd` plus about $2 of infrastructure per user at stage 1.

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
