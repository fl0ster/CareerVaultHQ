# Job repository on AWS (MVP)

This runs the job repository on the cheapest AWS setup that has a public IPv4: **one Lightsail
instance (`nano_3_0`, about $5/month)** with a free static IP. Caddy in front of the container
gets a Let's Encrypt certificate on its own. The data is SQLite on the instance disk.

It skips several things on purpose: there are **no backups, no monitoring and no load
balancer**. The one safeguard is an AWS Budget that emails you about the Lightsail bill. If the instance is lost, the postings are lost too. The scraper scrapes them
again and the apps re-read the feed, so you lose only the enrichments and the history.

The scraper does not run here. Run it wherever you like, for example on the Raspberry Pi, and
point it at this repository (step 4).

## 1. Prerequisites

- Terraform ≥ 1.5 and AWS credentials (`aws configure`, or `AWS_PROFILE`) allowed to manage
  Lightsail and Budgets.
- The image `ghcr.io/fl0ster/careervaulthq-job-repository` must be **public**: on GitHub go to
  Packages, then careervaulthq-job-repository, then Package settings, then Change visibility.
  CI publishes it from `main`.
- Optional: a domain. Without one, the URL is `https://<ip-with-dashes>.sslip.io`.

## 2. Deploy

```sh
cd deploy/aws/job-repository
terraform init
terraform apply -var 'budget_email=you@example.com' \
  -var 'openrouter_api_key=sk-or-...'   # optional: enables enrichment
# With your own domain: add -var 'domain=jobs.example.com', then point its A record at
# the static_ip output (Caddy retries the certificate until DNS resolves).
```

First boot takes a few minutes, while Docker is installed and the images are pulled. Check
it with:

```sh
curl "$(terraform output -raw url)/healthz"          # {"status":"ok"}
```

## 3. Point the app at it

The Pi's `docker-compose.yml` runs the bundled repository and scraper. To read this feed
instead, add a `docker-compose.override.yml` next to it:

```yaml
services:
  careervaulthq:
    environment: &remote
      JOB_REPOSITORY_URL: <terraform output -raw url>
      JOB_REPOSITORY_TOKEN: <terraform output -raw read_token>
  worker:
    environment: *remote
```

Then run `docker compose up -d` and `docker compose stop scraper job-repository`. Every app
install that should read this feed gets the same URL and read token.

## 4. Point a scraper at it

This is the one scraper allowed to push. It runs anywhere with outbound HTTPS:

```sh
docker run -d --name careervaulthq-scraper --restart unless-stopped -p 8100:8100 \
  -v scraper-state:/data -v "$PWD/sources:/sources:ro" \
  -e SCRAPER_REPOSITORY_URL="$(terraform output -raw url)" \
  -e SCRAPER_INGEST_TOKEN="$(terraform output -raw ingest_token)" \
  -e SCRAPER_ADMIN_TOKEN=<a secret for its config page> \
  ghcr.io/fl0ster/careervaulthq-scraper:main
```

Its config page at `http://<host>:8100/` shows the runs. A rejected token shows up there as
failed runs with `401`. Drop-in sources (`./sources`) are only on the scraper, so the
repository parses their pages with its generic parser. For full parsing, copy them to
`/opt/job-repository/sources` on the instance as well. They are picked up without a restart.

## Operating it

SSH in with the Lightsail console (browser SSH) or `ssh ubuntu@<static_ip>` with the
instance's key pair. Everything lives in `/opt/job-repository` (`compose.yml`, `.env`).

- **Update:** `cd /opt/job-repository && sudo docker compose pull && sudo docker compose up -d`
- **Logs:** `sudo docker compose logs -f job-repository` (capped at 30 MB per container)
- **Changing settings** (a token or the OpenRouter key): edit `.env`, then `sudo docker
  compose up -d`. Terraform ignores changes to the boot script on purpose: applying them
  would replace the instance and its database. A rotated token must also go to the apps or
  to the scraper. `terraform output` keeps showing the original values.
- **Cost:** the instance, about $5/month (check `aws lightsail get-bundles`), with 1 TB of
  transfer included. The static IP is free while attached.
- **Budget alarm:** AWS Budgets emails `budget_email` when this month's Lightsail spend passes
  80% of `budget_limit_usd` (default $10), or when the forecast for the month passes 100%. The
  budget counts only Lightsail, so other spend on the account does not trigger it. Budgets
  without actions are free.
- **Tear down:** `terraform destroy`. This deletes the instance and its data.

The tokens and the OpenRouter key are in the local Terraform state (`terraform.tfstate`) and
in the instance's boot data. Keep the state file private (it is git-ignored here).
