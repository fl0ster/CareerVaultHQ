# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Turn the landing page's parallax layers into web-sized WebP files.

    uv run design/landing/tools/build_layers.py

Inputs: ``design/landing/source/``, four 2688x1512 layers painted to stay in register:
the sky (``bg_layer.jpeg``), the forest (``middle_layer.png``), the flying magpie
(``mascot.png``) and the foreground foliage (``fb_layer.png``). All but the sky are
transparent.

Outputs: ``frontend/src/landing/art/<name>-<width>.webp`` at each of ``WIDTHS``. The magpie
is cropped to its own bounds first, so the page can size and place it apart from the scene.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source"
OUT = ROOT.parents[1] / "frontend" / "src" / "landing" / "art"

LAYERS = {
    "sky": "bg_layer.jpeg",
    "forest": "middle_layer.png",
    "magpie": "mascot.png",
    "foliage": "fb_layer.png",
}
WIDTHS = [1280, 2560]
# The magpie is shown well under half the viewport wide, so it needs less.
MAGPIE_WIDTHS = [720, 1440]
QUALITY = 82


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, file in LAYERS.items():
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
    main()
