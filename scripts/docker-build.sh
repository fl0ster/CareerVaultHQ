#!/usr/bin/env sh
# Cross-build the app and scraper images for Raspberry Pi 2 (ARMv7) and export them as tarballs.
# Usage: scripts/docker-build.sh [tag]
#   -> build/careervaulthq-<tag>.tar.gz and build/careervaulthq-scraper-<tag>.tar.gz
# On the Pi: docker load < <tarball>, then set IMAGE / SCRAPER_IMAGE in .env to the loaded tags.
set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

TAG="${1:-latest}"
OUT_FOLDER="build"
mkdir -p "${OUT_FOLDER}"

build() {
  name="$1"
  dockerfile="$2"
  image="${name}:${TAG}"
  out="${OUT_FOLDER}/${name}-${TAG}.tar.gz"
  docker buildx build --platform linux/arm/v7 -f "${dockerfile}" -t "${image}" --load .
  docker save "${image}" | gzip > "${out}"
  echo "Finished build: ${out}"
}

build careervaulthq Dockerfile
build careervaulthq-scraper scraper/Dockerfile
