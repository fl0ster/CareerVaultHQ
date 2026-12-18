#!/usr/bin/env sh
# Run the whole stack locally (including the bundled scraper) from the repo root.
# Extra profiles: COMPOSE_PROFILES=scraper,tools scripts/run-docker-in-emulation.sh
set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$(dirname "$SCRIPT_DIR")"

COMPOSE_PROFILES="${COMPOSE_PROFILES:-scraper}" docker compose -f docker-compose.yml up -d
