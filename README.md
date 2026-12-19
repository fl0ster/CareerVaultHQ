<p align="center">
  <img src="docs/readme/magpie.webp" alt="The Pica magpie, flying with a gold coin marked JOB" width="200">
</p>

<h1 align="center">Pica</h1>

<p align="center"><strong>Your job search organised. Fully Yours.</strong></p>

<p align="center">
  A career record that keeps everything, and a job search that runs on top of it.<br>
  Open source, and it runs on your own computer or a Raspberry Pi.
</p>

---

Most job trackers only exist while you are applying. Pica keeps your whole career: every
position, achievement and note, long after the search ends. When you look for work again, it
finds listings that fit you, writes a CV for each one and tracks every application to an offer.
All of it lives in one database file on your own disk.

## What it does

### Start with the CV you already have

Drop in your CV and Pica reads it into a timeline of your positions, education and certificates.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/readme/import-light.webp">
  <img src="docs/readme/import.webp" alt="A CV is dropped on an empty My Career page and read into a timeline of positions, education and a certificate." width="800">
</picture>

### Find the right jobs for you

Pica scrapes job boards for you. New listings arrive scored against your history and goals,
and each score comes with its reasons. Swipe to keep or pass.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/readme/jobs-light.webp">
  <img src="docs/readme/jobs.webp" alt="New listings are scored one by one, then land in the jobs inbox, where a score's reasons are shown and listings are swiped through." width="800">
</picture>

### Apply with a custom-made CV

Each application gets a CV written for that listing from your full history. Each position's
tailored text sits beside the work history it came from. Trim or drop roles, rewrite the
headline and regenerate. The CV is compiled to PDF with LaTeX.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/readme/cv-light.webp">
  <img src="docs/readme/cv.webp" alt="An application's CV: tailored text beside the work history it came from, a role trimmed and another dropped, then the headline rewritten and the CV regenerated." width="800">
</picture>

### Track every application right to an offer

Add interview rounds, move the application to Offer, then weigh it against your other offers,
with an AI recommendation for each.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/readme/tracking-light.webp">
  <img src="docs/readme/tracking.webp" alt="An interview round is added, the application moves to Offer, and the Offers page compares it with another offer." width="800">
</picture>

### Keep growing your career record

Once you land the job, log what you did in a line, right from the dashboard. Pica files it on
the position and works it into that month's summary, ready for the next search.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/readme/journal-light.webp">
  <img src="docs/readme/journal.webp" alt="A journal note is logged from the dashboard, then shown on the position and in that month's summary." width="800">
</picture>

### And also

- **Gmail, if you want it.** Rejection emails mark the application for you, through a script in your own Google account.
- **AI costs in plain sight.** Every AI call is logged with what it cost, under a monthly limit you set.
- **Companies you remember.** Tag companies and keep notes on them, so you never apply blind twice.
- **Offers side by side.** Pay on one monthly scale, the skills each asks for, and a 1 to 10 score for each as a career move.
- **Any job by link.** Paste a listing's link from any site and Pica reads it in.
- **Only the roles you want.** Pick role categories, each rated by how well it fits your history.
- **Your own AI models.** Pick the model for each AI task, or use any OpenAI-compatible server, including one on your own machine.
- **Take it with you.** Export all your data to plain JSON files whenever you like.

## Install

### What you need

- **A computer with [Docker](https://docs.docker.com/get-started/get-docker/).** Linux, macOS or
  Windows. A Raspberry Pi 2 is enough: there are images for amd64, arm64 and armv7.
- **An [OpenRouter key](https://openrouter.ai/keys)** for the AI parts. OpenRouter charges for
  what you use, and Pica shows every cost on its Cost settings page.

### Linux and Raspberry Pi

```sh
mkdir pica && cd pica
curl -fsSL -o docker-compose.yml https://raw.githubusercontent.com/fl0ster/PicaJob/main/docker-compose.yml
curl -fsSL -o .env https://raw.githubusercontent.com/fl0ster/PicaJob/main/.env.example
nano .env               # paste your key after OPENROUTER_API_KEY=, save with Ctrl+O, close with Ctrl+X
docker compose up -d
```

### macOS

```sh
mkdir pica && cd pica
curl -fsSL -o docker-compose.yml https://raw.githubusercontent.com/fl0ster/PicaJob/main/docker-compose.yml
curl -fsSL -o .env https://raw.githubusercontent.com/fl0ster/PicaJob/main/.env.example
open -e .env            # paste your key after OPENROUTER_API_KEY= and save
docker compose up -d
```

### Windows (PowerShell)

Type `curl.exe` in full: plain `curl` means something else in PowerShell.

```powershell
mkdir pica; cd pica
curl.exe -fsSL -o docker-compose.yml https://raw.githubusercontent.com/fl0ster/PicaJob/main/docker-compose.yml
curl.exe -fsSL -o .env https://raw.githubusercontent.com/fl0ster/PicaJob/main/.env.example
notepad .env            # paste your key after OPENROUTER_API_KEY= and save
docker compose up -d
```

### Create your account right away

Open `http://localhost:8000`, or `http://<pi-address>:8000` from another computer. The first
start takes a few minutes while the images download.

**Create your account on that first visit.** Anyone on your network can reach Pica, and until
the account exists, the first visitor gets to make it. After that it is the only account. A
setup wizard then walks you through your CV and details.

Forgot the password? This prints a new one and signs out every browser:

```sh
docker compose exec pica python -m app.services.auth reset-password <username>
```

## Update

When a new release is out, a **New version** ribbon appears on the dashboard card in the menu.
Then, in the folder with `docker-compose.yml`:

```sh
docker compose pull      # download the new images
docker compose up -d     # restart on them: your data is kept, upgrades run on start
docker image prune -f    # optional: free the space of the old images
```

The server asks GitHub for the latest release every few hours. To stop that, set
`UPDATE_CHECK=false` in `.env`.

To update automatically, run [Watchtower](https://containrrr.dev/watchtower/) next to Pica:

```sh
docker run -d --name watchtower -v /var/run/docker.sock:/var/run/docker.sock \
  containrrr/watchtower pica pica-worker pica-scheduler
```

To stay on one version, set `IMAGE=` in `.env`:

- `ghcr.io/fl0ster/picajob:latest` (the default) follows every release.
- `ghcr.io/fl0ster/picajob:1.2` gets only the patch releases of 1.2.
- `ghcr.io/fl0ster/picajob:1.2.3` stays on that release.
- `ghcr.io/fl0ster/picajob:main` follows every change, released or not.

## Your data

Everything about you is in one SQLite file on the `careervaulthq-data` Docker volume. Back it
up, move it, or keep it off the internet. **Settings → Import & Export** saves all of it as JSON.

Only public job postings come in from outside. Nothing about you leaves your machine except the
AI calls to the model provider you chose.

## How it works

`docker compose up -d` starts a few small containers:

- **pica**: the app you open on port 8000.
- **worker** and **scheduler**: run the background work, such as scoring jobs, writing CVs and checking Gmail.
- **scraper**: visits the job boards on a schedule. Its settings page is at `http://<pi-address>:8100`.
- **job repository**: reads the pages the scraper fetched and hands the listings to the app.
- **redis**: the queue between them.

## Optional extras

### Add a job board

Drop a `<key>.py` source module into the `sources` folder next to `docker-compose.yml`. It
appears on the scraper's settings page (`http://<pi-address>:8100`), where you turn sources on
or off, set how often each runs, or run one now. Its postings reach the Jobs page with the next
sync. The module contract is in
[`packages/jobsources/pica_jobsources/sources/__init__.py`](packages/jobsources/pica_jobsources/sources/__init__.py).

Set `SCRAPER_ADMIN_TOKEN` in `.env` to put a password on that page.

### Choose your AI models

Every AI task has a default OpenRouter model. To change them, or to send them to your own
OpenAI-compatible server (Ollama, LM Studio, vLLM and others):

```sh
docker compose exec pica cp llm_models.example.toml /data/llm_models.toml
# edit /data/llm_models.toml on the volume, then:
docker compose restart pica worker
```

The example file explains every setting.

### Run the job repository somewhere else

The scraper and the job repository can also run on another server, for example so that one
feed serves several machines. See [`job-repository/README.md`](job-repository/README.md) and
[`scraper/README.md`](scraper/README.md).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for running Pica from source and how releases work.

## Licence

The code is free software under the [GNU Affero General Public License v3.0 or later](LICENSE).
If you host a modified version for other people, you must offer them its source.

The Pica name, the magpie and the brand art are not under the AGPL: they are © Filip Loster,
all rights reserved. You may run Pica and self-host a modified copy for yourself with the brand in
place. A fork you publish or host for others needs its own name and art. See [`BRAND.md`](BRAND.md).

The location picker's cities are from [GeoNames](https://www.geonames.org), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
