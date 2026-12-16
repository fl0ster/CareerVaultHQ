# Landing page clips

The feature clips on the landing page (`frontend/src/landing/clips/`) are recordings of the
real app running on a made-up career: Alex Kowalski, a backend engineer. Nothing is mocked in the
browser. The backend runs as usual on a demo SQLite database, and only the LLM is swapped for
canned answers (`fake_llm.py`), so recording is free and comes out the same every time. The
CV import, the jobs, the tailored CV, the tracking and the journal are recorded twice, in the dark
theme (`import`, `jobs`, `cv`, `tracking`, `journal`) and the light one (`import-light`, `jobs-light`,
`cv-light`, `tracking-light`, `journal-light`); the page plays the one that matches its theme.

```sh
./run.sh                 # everything: build, seed, serve, record every clip, encode
./run.sh jobs jobs-light # or only some of them
```

It needs uv, Node, Redis on `localhost:6379` (it uses database 9), Google Chrome, `pdflatex` and
ffmpeg with libvpx-vp9, libx264 and libwebp. To use another ffmpeg build, set `FFMPEG=/path/to/ffmpeg`.
A static build is one `uv run --no-project --with imageio-ffmpeg python -c "import imageio_ffmpeg;
print(imageio_ffmpeg.get_ffmpeg_exe())"` away.

The jobs clip is recorded twice, `jobs` in the dark theme and `jobs-light` in the light one; the
landing page plays the one matching its theme (`light` in `clips/index.ts`). In it, a feed sync's
listings (`INCOMING_JOBS`) arrive while it records: they are seeded unscored, and the clip queues
them for the worker, which scores them one every few seconds.

## The parts

- `demo_data.py`: the persona, the positions, the listings, the applications and the journal notes.
  Two positions overlap on purpose, for the CV clip: Lumen Labs runs three months into Fjord
  Systems (the CV trims it) and a freelance gig sits inside the Fjord Systems years (the CV drops it).
  Northwind's application has every round held, for the tracking clip: it adds one more, holds it and
  sets the offer, which the Offers page weighs against Kestrel Pay's (`growth`: each offer's canned
  career-growth assessment; the demo worker takes a few seconds over it, so the clip shows it coming).
  The journal clip logs a note from the dashboard: two of the suggestions (`JOURNAL_LIVE_PICKS`, out
  of `JOURNAL_SUGGESTIONS`) and a typed line (`JOURNAL_LIVE_NOTE`). The fake LLM polishes a note
  sentence by sentence, and the month is summed up again with it.
- `seed.py`: writes that data through the app's own models and services. It renders the CVs with
  the real pipeline, refreshes the journal and assesses the seeded offer's career growth. `demo.py seed --empty` gives a fresh install
  instead, for the CV-import clip: it signs up and skips the setup wizard off camera, then drops
  the CV on My Career's empty timeline.
- `demo.py`: `seed`, `api` and `worker` on the demo database, under `.state/<db>/`, and
  `reset-incoming` / `incoming`, which the jobs clip runs to undo an earlier take and queue the
  incoming listings. The full database is served on port 8010 (and a second one, `full-light`, on
  8013 for the light CV, tracking and journal clips) and the empty ones on 8011 (dark) and 8012 (light). Sign in as
  `demo` / `magpie-demo-2026`
  to look around.
- `record.mjs`: drives Chrome with Playwright through each clip. It shows a cursor and records
  the screen at 2× density.
- `encode.sh`: turns the frames into a WebM (VP9), an MP4 (H.264) and a WebP poster at 1600px
  wide. `poster_at` picks the poster frame.

The clips change the database (an application is accepted, a CV tailored, a note logged), so
`run.sh` seeds again on every run. Two demos on one Redis would take each other's jobs: give a
second one its own database with `LANDING_DEMO_REDIS=redis://localhost:6379/<n>`.
