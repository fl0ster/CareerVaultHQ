#!/usr/bin/env bash
# Turns the frames record.mjs captured into the landing page's clips:
#   frontend/src/landing/clips/<clip>.webm (VP9), <clip>.mp4 (H.264) and <clip>-poster.webp.
# Usage: ./encode.sh [clip...]   (default: all of them). FFMPEG=/path/to/ffmpeg to use another build.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/../../frontend/src/landing/clips"
FFMPEG="${FFMPEG:-ffmpeg}"
WIDTH="${WIDTH:-1600}" # Twice the widest the page shows a clip at, so it stays sharp on retina.
mkdir -p "$OUT"

# The poster: the frame a reader sees before the clip plays (and instead of it, with reduced
# motion). Seconds from the start, or negative from the end.
poster_at() {
  case "$1" in
    import | import-light) echo 11 ;;
    jobs | jobs-light) echo 9 ;;
    cv | cv-light) echo 21 ;;
    tracking | tracking-light) echo -0.4 ;;
    journal | journal-light) echo -0.4 ;;
    *) echo 1 ;;
  esac
}

for clip in "${@:-import import-light jobs jobs-light cv cv-light tracking tracking-light journal journal-light}"; do
  for name in $clip; do
    list="$HERE/.state/frames/$name/frames.ffconcat"
    [[ -f "$list" ]] || { echo "no frames for $name: run node record.mjs $name first" >&2; exit 1; }
    scale="fps=30,scale=$WIDTH:-2:flags=lanczos:out_range=tv,format=yuv420p"
    "$FFMPEG" -y -loglevel error -f concat -safe 0 -i "$list" -vf "$scale" -an \
      -c:v libvpx-vp9 -b:v 0 -crf 40 -row-mt 1 -deadline good -cpu-used 2 "$OUT/$name.webm"
    "$FFMPEG" -y -loglevel error -f concat -safe 0 -i "$list" -vf "$scale" -an \
      -c:v libx264 -preset slow -crf 29 -profile:v high -movflags +faststart "$OUT/$name.mp4"
    at="$(poster_at "$name")"
    if [[ "$at" == -* ]]; then seek=(-sseof "$at"); else seek=(-ss "$at"); fi
    "$FFMPEG" -y -loglevel error "${seek[@]}" -i "$OUT/$name.mp4" -frames:v 1 -vf "scale=$WIDTH:-2" \
      -c:v libwebp -quality 82 "$OUT/$name-poster.webp"
    printf '%-9s %s\n' "$name" "$(cd "$OUT" && du -h "$name.webm" "$name.mp4" "$name-poster.webp" | tr '\n' ' ')"
  done
done
