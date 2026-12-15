# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Turn the landing page's parallax layers into web-sized WebP files.

    uv run design/landing/tools/build_layers.py          # the dark (Sunset) scene
    uv run design/landing/tools/build_layers.py light    # the light (Sunrise) scene

Inputs: ``design/landing/source/``, four 2688x1512 layers painted to stay in register:
the sky (``bg_layer.jpeg``), the forest (``middle_layer.png``), the flying magpie
(``mascot.png``) and the foreground foliage (``fb_layer.png``). All but the sky are
transparent.

The light scene is in ``design/landing/source/light/``: the same sky, forest and foliage
repainted on a bright morning (Nano Banana 3, from the dark layers as references). Its forest
and foliage carry the dark layers' own transparency masks, so the two scenes stay in register
(the forest without the faint pines the dark source holds, which the page's dark forest doesn't show);
its sky is framed like the page's dark sky (2560x1836), with its sun's disc and glow warmed
(only the sky's yellow pixels, the buildings as painted) so it reads like the dark sky's. The
magpie is shared.

Outputs: ``frontend/src/landing/art/<name>-<width>.webp`` at each of ``WIDTHS`` (``<name>-light``
for the light scene). The magpie is cropped to its own bounds first, so the page can size and
place it apart from the scene.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source"
OUT = ROOT.parents[1] / "frontend" / "src" / "landing" / "art"

SCENES = {
    "dark": {
        "sky": "bg_layer.jpeg",
        "forest": "middle_layer.png",
        "magpie": "mascot.png",
        "foliage": "fb_layer.png",
    },
    "light": {
        "sky-light": "light/bg_layer.jpeg",
        "forest-light": "light/middle_layer.png",
        "foliage-light": "light/fb_layer.png",
    },
}
WIDTHS = [1280, 2560]
# The magpie is shown well under half the viewport wide, so it needs less.
MAGPIE_WIDTHS = [720, 1440]
QUALITY = 82


def main(scene: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, file in SCENES[scene].items():
        image = Image.open(SRC / file)
        image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "P") else "RGB")
        widths = WIDTHS
        if name == "magpie":
            image = image.crop(image.getchannel("A").getbbox())
            widths = MAGPIE_WIDTHS
        for width in widths:
            height = round(image.height * width / image.width)
            small = image.resize((width, height), Image.LANCZOS)
            path = OUT / f"{name}-{width}.webp"
            small.save(path, quality=QUALITY, method=6)
            print(f"{path.relative_to(ROOT.parents[1])}: {width}x{height}, {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dark")
