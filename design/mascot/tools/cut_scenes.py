# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10", "numpy>=1.26", "scipy>=1.11"]
# ///
"""Key the setup wizard's step scenes onto transparency.

    uv run design/mascot/tools/cut_scenes.py

Inputs: ``design/mascot/source/scenes/*.png``, one generated scene per wizard step (the
magpie with that step's prop) on chroma green. The prompts are in ``mascot/prompts.md``.

Outputs: ``frontend/src/onboarding/art/<step>.webp``, transparent, ``SIZE`` px square. The
scenes keep their generated framing (the bird at about the same scale in each), so the art
doesn't jump in size from one step to the next; the page puts them on the ``stage`` disc.

Every opaque pixel is re-filled with the nearest palette colour, so the art is perfectly
flat and in the brand's exact colours; only the edge alpha keeps the anti-aliasing.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source" / "scenes"
OUT = ROOT.parents[1] / "frontend" / "src" / "onboarding" / "art"
STEPS = ["password", "cv", "details", "career"]
SIZE = 640  # crisp on the 288px desktop stage at 2x

# Magpie black, white and blue, and the sun the props may use.
PALETTE = np.array([[22, 22, 26], [255, 253, 249], [18, 51, 142], [246, 184, 41]], np.float32)


def flatten(fg: np.ndarray) -> np.ndarray:
    """Each pixel's nearest palette colour."""
    d = ((fg[:, :, None, :] - PALETTE[None, None]) ** 2).sum(-1)
    return PALETTE[d.argmin(-1)]


def key(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The de-spilled foreground colour and its alpha. Alpha comes from how green each pixel
    is, measured against the scene's own background: the generated green is never quite
    pure, so a fixed key would leave a faint veil."""
    a = np.asarray(Image.open(path).convert("RGB"), np.float32)
    border = np.concatenate(
        [a[:8].reshape(-1, 3), a[-8:].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)]
    )
    bg = np.median(border, axis=0)
    greenness = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    bg_greenness = bg[1] - max(bg[0], bg[2])
    alpha = np.clip((0.85 * bg_greenness - greenness) / (0.7 * bg_greenness), 0, 1)
    fg = (a - (1 - alpha[..., None]) * bg) / np.maximum(alpha[..., None], 1e-3)
    return np.clip(fg, 0, 255), alpha


def cut(step: str) -> None:
    rgb, alpha = key(SRC / f"{step}.png")
    colour = np.where(alpha[..., None] > 0, flatten(rgb), 0)
    rgba = np.dstack([colour, alpha * 255]).round().astype(np.uint8)
    im = Image.fromarray(rgba, "RGBA")
    # Premultiplied resize, so the edges keep their colour.
    small = im.convert("RGBa").resize((SIZE, SIZE), Image.Resampling.LANCZOS).convert("RGBA")
    small.save(OUT / f"{step}.webp", lossless=True, method=6)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for step in STEPS:
        cut(step)
    print(f"wrote {len(STEPS)} scenes to {OUT}")


if __name__ == "__main__":
    main()
