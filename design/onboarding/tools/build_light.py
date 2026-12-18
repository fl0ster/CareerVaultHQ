# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10", "numpy", "scipy"]
# ///
"""Turn the setup wizard's light (Sunrise) parallax art into the WebP layers the wizard shows.

    uv run design/onboarding/tools/build_light.py

Inputs: ``design/onboarding/source/light/``, the wizard's seven dark layers repainted on a bright
morning by Nano Banana 3 (each from its dark layer as the reference), named like the dark WebPs:
the sky (``bg_0``), the middle scenes (``bg_1_0`` to ``bg_1_3`` per wizard step, ``bg_1_login``
for sign-in) and the foreground foliage (``bg_2``). All but the sky were painted on a flat pale
lilac ground, which is keyed out here.

``bg_1_1`` (the flying magpie) is the shared ground: the other scenes were painted as edits of
it. Each of them keeps only what it adds (the safe, the typewriter, the papers) and lays that on
``bg_1_1``'s ground with the bird taken out, so every step's ground is the same pixels and a
step change crossfades only the scene's objects, as in the dark set.

Outputs: ``frontend/src/onboarding/art/parallax/light/<name>.webp``, 1512x2688 like the dark set.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source" / "light"
OUT = ROOT.parents[1] / "frontend" / "src" / "onboarding" / "art" / "parallax" / "light"

SIZE = (1512, 2688)
QUALITY = 82
SHARED = "bg_1_1"
SCENES = ["bg_1_0", "bg_1_2", "bg_1_3", "bg_1_login"]

# Keying: a pixel this close to the flat ground (largest channel difference) is ground, this far
# is fully opaque; between, the edge's coverage.
NEAR, FAR = 8, 34
# Flat patches smaller than this are part of the art (a highlight), not ground showing through.
MIN_HOLE = 400


def load(name: str) -> np.ndarray:
    return np.asarray(Image.open(SRC / f"{name}.png").convert("RGB"), dtype=np.float32)


def key(rgb: np.ndarray) -> np.ndarray:
    """RGBA with the flat lilac ground keyed out and its tint taken off the edges."""
    # The ground is the commonest colour: no part of the art is that flat.
    colours, counts = np.unique(rgb.reshape(-1, 3).astype(np.uint8), axis=0, return_counts=True)
    ground = colours[np.argmax(counts)].astype(np.float32)
    dist = np.abs(rgb - ground).max(axis=2)
    flat, count = ndimage.label(dist < NEAR)
    sizes = ndimage.sum(np.ones_like(dist), flat, index=np.arange(1, count + 1))
    open_ground = np.isin(flat, np.nonzero(sizes >= MIN_HOLE)[0] + 1)
    # Only pixels at the ground's edge are partly covered: a pale rock or highlight inside the art stays whole.
    edge = ndimage.binary_dilation(open_ground, iterations=4)
    alpha = np.where(edge, np.clip((dist - NEAR) / (FAR - NEAR), 0, 1), 1.0)
    alpha[open_ground] = 0
    a = alpha[..., None]
    colour = np.where(a > 0.02, ground + (rgb - ground) / np.maximum(a, 0.02), rgb)
    return np.dstack([np.clip(colour, 0, 255), alpha * 255])


def without_bird(rgba: np.ndarray) -> np.ndarray:
    """The shared scene's ground alone: only the largest opaque piece is kept."""
    parts, count = ndimage.label(rgba[..., 3] > 0)
    sizes = ndimage.sum(np.ones(parts.shape), parts, index=np.arange(1, count + 1))
    keep = parts == (np.argmax(sizes) + 1)
    keep = ndimage.binary_dilation(keep, iterations=2)
    out = rgba.copy()
    out[..., 3] *= keep
    return out


def added(scene: np.ndarray, shared: np.ndarray) -> np.ndarray:
    """A soft mask, 0 to 1, over what a scene adds to the shared one (its objects and their shadows)."""
    diff = np.abs(ndimage.uniform_filter(scene, (5, 5, 1)) - ndimage.uniform_filter(shared, (5, 5, 1))).max(axis=2)
    mask = ndimage.binary_opening(diff > 28, iterations=3)
    parts, count = ndimage.label(mask)
    sizes = ndimage.sum(mask, parts, index=np.arange(1, count + 1))
    mask = np.isin(parts, np.nonzero(sizes >= 3000)[0] + 1)
    mask = ndimage.binary_fill_holes(ndimage.binary_dilation(mask, iterations=14))
    return np.clip(ndimage.gaussian_filter(mask.astype(np.float32), 5), 0, 1)


def over(top: np.ndarray, bottom: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Blend two RGBA layers by a mask, in premultiplied colour."""
    m = mask[..., None]
    pa, pb = top[..., 3:] / 255, bottom[..., 3:] / 255
    alpha = pa * m + pb * (1 - m)
    colour = (top[..., :3] * pa * m + bottom[..., :3] * pb * (1 - m)) / np.maximum(alpha, 1e-4)
    return np.dstack([colour, alpha * 255])


def save(name: str, pixels: np.ndarray) -> None:
    mode = "RGBA" if pixels.shape[2] == 4 else "RGB"
    image = Image.fromarray(np.clip(pixels, 0, 255).round().astype(np.uint8), mode).resize(SIZE, Image.LANCZOS)
    path = OUT / f"{name}.webp"
    image.save(path, quality=QUALITY, method=6)
    print(f"{path.relative_to(ROOT.parents[1])}: {image.width}x{image.height}, {path.stat().st_size // 1024} KB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    save("bg_0", load("bg_0"))
    save("bg_2", key(load("bg_2")))

    shared_rgb = load(SHARED)
    shared = key(shared_rgb)
    save(SHARED, shared)
    ground = without_bird(shared)
    for name in SCENES:
        rgb = load(name)
        save(name, over(key(rgb), ground, added(rgb, shared_rgb)))


if __name__ == "__main__":
    main()
