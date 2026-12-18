# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Assemble the setup-pose bird from the rig parts on a transparent canvas, cropped to its box.

Used only by the background exploration board in this folder (round1.html, round2.html):
    uv run design/mascot/explore/backgrounds/assemble_bird.py
"""

import json
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PARTS = HERE.parents[1] / "parts"
ORDER = ["tail", "leg-back", "leg-front", "body", "head", "eye", "pupil", "beak-upper", "beak-lower", "wing"]

meta = json.loads((PARTS / "parts.json").read_text())
scale = meta["_meta"]["out_scale"]
sw, sh = meta["_meta"]["source_size"]
canvas = Image.new("RGBA", (int(sw * scale), int(sh * scale)), (0, 0, 0, 0))
for name in ORDER:
    p = meta[name]
    canvas.alpha_composite(Image.open(PARTS / f"{name}.png"), (round(p["x"] * scale), round(p["y"] * scale)))
canvas.crop(canvas.getbbox()).save(HERE / "bird.png")
