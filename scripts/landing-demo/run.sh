#!/usr/bin/env bash
# Re-record the landing page's feature clips in one go: build the frontend, seed the demo
# databases, serve them (with the fake LLM), record every clip (or the ones named) and encode
# them into frontend/src/landing/clips/. Needs uv, Node, Redis on localhost:6379, Google
# Chrome, pdflatex and ffmpeg (FFMPEG=/path/to/ffmpeg for another build).
# Usage: ./run.sh [clip...]
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd ../.. && pwd)"
demo() { uv run --quiet --project "$ROOT/backend" python demo.py "$@"; }

(cd "$ROOT/frontend" && npm run build >/dev/null)
[[ -d node_modules ]] || PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --silent

demo seed
demo seed --db full-light
demo seed --empty --db fresh
demo seed --empty --db fresh-light
mkdir -p .state
pids=()
# uv does not pass SIGTERM on to the Python it runs: stop the children, then uv itself.
stop() { for pid in "${pids[@]}"; do pkill -TERM -P "$pid" 2>/dev/null; kill "$pid" 2>/dev/null; done; true; }
trap stop EXIT
demo api > .state/api-full.log 2>&1 & pids+=($!)
demo worker > .state/worker-full.log 2>&1 & pids+=($!)
# The CV and tracking clips change the data (a CV regenerated, an offer made): their light takes
# get a full database of their own.
demo api --db full-light --port 8013 > .state/api-full-light.log 2>&1 & pids+=($!)
demo worker --db full-light > .state/worker-full-light.log 2>&1 & pids+=($!)
demo api --db fresh --port 8011 > .state/api-fresh.log 2>&1 & pids+=($!)
demo worker --db fresh > .state/worker-fresh.log 2>&1 & pids+=($!)
demo api --db fresh-light --port 8012 > .state/api-fresh-light.log 2>&1 & pids+=($!)
demo worker --db fresh-light > .state/worker-fresh-light.log 2>&1 & pids+=($!)
for port in 8010 8011 8012 8013; do
  for _ in $(seq 60); do curl -sf "http://localhost:$port/api/auth/state" >/dev/null && break; sleep 0.5; done
done

node record.mjs "$@"
./encode.sh "$@"
