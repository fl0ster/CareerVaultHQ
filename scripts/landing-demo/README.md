# Landing page clips

The five feature clips on the landing page (`frontend/src/landing/clips/`) are recordings of the
real app running on a made-up career: Alex Kowalski, a backend engineer. Nothing is mocked in the
browser. The backend runs as usual on a demo SQLite database, and only the LLM is swapped for
canned answers (`fake_llm.py`), so recording is free and comes out the same every time.

```sh
./run.sh                 # everything: build, seed, serve, record all five clips, encode
./run.sh cv tracking     # or only some of them
```

It needs uv, Node, Redis on `localhost:6379` (it uses database 9), Google Chrome, `pdflatex` and
ffmpeg with libvpx-vp9, libx264 and libwebp. To use another ffmpeg build, set `FFMPEG=/path/to/ffmpeg`.
A static build is one `uv run --no-project --with imageio-ffmpeg python -c "import imageio_ffmpeg;
print(imageio_ffmpeg.get_ffmpeg_exe())"` away.

## The parts

- `demo_data.py`: the persona, the positions, the listings, the applications and the journal notes.
- `seed.py`: writes that data through the app's own models and services. It renders the CVs with
  the real pipeline and refreshes the journal. `demo.py seed --empty` gives a fresh install
  instead, for the CV-import clip.
- `demo.py`: `seed`, `api` and `worker` on the demo database, under `.state/<db>/`. The full
  database is served on port 8010 and the empty one on 8011. Sign in as `demo` / `magpie-demo-2026`
  to look around.
- `record.mjs`: drives Chrome with Playwright through each clip. It shows a cursor and records
  the screen at 2× density.
- `encode.sh`: turns the frames into a WebM (VP9), an MP4 (H.264) and a WebP poster at 1600px
  wide. `poster_at` picks the poster frame.

The clips change the database (an application is accepted, a CV tailored, a note logged), so
`run.sh` seeds again on every run.
