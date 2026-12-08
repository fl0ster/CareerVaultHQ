# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Build the magpie's Spine 4.2 rig (skeleton JSON + atlas) and brand images.

    uv run design/mascot/tools/build_rig.py

Reads ``design/mascot/parts/`` (written by ``cut_parts.py``) and writes:

* ``frontend/src/mascot/rig/magpie.json``: Spine 4.2 skeleton, skin and animations
* ``frontend/src/mascot/rig/magpie.atlas`` + ``magpie.png``: Spine atlas, one page
* ``frontend/src/mascot/rig/magpie-mark.png`` + ``mark.ts``: static head mark and its ratio
* ``frontend/public/favicon.png`` / ``apple-touch-icon.png``: head on blue / full-bleed sun
* ``design/mascot/spine/``: a copy of the skeleton, atlas and images for the Spine Editor
  (Import Data -> magpie.json)

Everything here is the single source of truth for the rig: bone layout, draw
order and every animation are written in code below, so a rebuild is
deterministic and reviewable. Coordinates are authored in *source* pixels of
``magpie-master.png`` (y down) and converted to skeleton units (atlas pixels,
y up) by ``P()``.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[3]
PARTS = REPO / "design" / "mascot" / "parts"
SPINE_COPY = REPO / "design" / "mascot" / "spine"
RIG = REPO / "frontend" / "src" / "mascot" / "rig"
PUBLIC = REPO / "frontend" / "public"

SUN = (246, 184, 41)  # --sun
BLUE = (58, 79, 200)  # --accent
# The working props: an earthworm and the dirt it comes out of. Warm and earthy,
# so they read against the feather stage in both themes and against the white belly.
WORM = (236, 124, 146)
WORM_RING = (212, 96, 120)
DIRT = (128, 88, 58)
DIRT_DARK = (78, 50, 34)

parts = json.loads((PARTS / "parts.json").read_text())
S = parts["_meta"]["out_scale"]  # source px -> skeleton units
ORIGIN = (440.0, 798.0)  # source px of the skeleton root: on the ground, between the feet

# The fixed frame every animation fits in (source px). The player fits this box
# into the canvas, so the bird never rescales between moods. Its centre (x 442) is
# the centre of the head and body, not of all the bird's pixels (x 500): the long thin
# tail would otherwise pull the bird left of its stage disc's centre.
FRAME = (32.0, 100.0, 852.0, 820.0)

HOLE = (292.0, 772.0)  # source px of the worm hole's centre
GRIP = (206.0, 281.0)  # source px, between the beak halves: where the worm is held
WORM_SEGS = 4

# `celebrate` zooms the view in on the face: FACE (head plus beak) is carried to
# FACE_AT and scaled by FACE_ZOOM. FACE_AT sits above the frame's centre because the
# bird is pushed below its stage disc's centre.
FACE = (335.0, 292.0)
FACE_AT = (452.0, 420.0)
FACE_ZOOM = 1.75
# Source px of the sparkles: above the beak, above the crown, behind the head, under the chin.
# Close enough to the face that they stay inside the stage disc when zoomed.
SPARKS = [(210.0, 180.0), (440.0, 160.0), (500.0, 300.0), (212.0, 402.0)]

# `weekend`: a beach day. The bird stands where it always does, in a Hawaiian shirt
# (cut by cut_parts.py), with a coconut drink on the ground in front of its beak and a
# palm tree at the right edge of the stage, cropped by the disc. Source px.
DRINK_AT = (252.0, 798.0)  # the coconut's bottom, on the ground
COCONUT_R = 70
# The sip pose: body and head rotation, and crouch in skeleton units. The straw's top
# is where the beak's grip lands in this pose, so the beak closes on the straw.
SIP_POSE = (24.0, 66.0, -14.0)
PALM_BASE = (800.0, 900.0)  # the trunk's foot, below the disc: the whole tree sways from here
PALM_CROWN = (745.0, 238.0)
TRUNK = (150, 102, 64)
TRUNK_DARK = (112, 74, 46)
SHELL = (110, 72, 46)  # coconuts, on the tree and in front of the bird
SHELL_DARK = (78, 50, 32)
FROND = (58, 160, 96)
FROND_DARK = (34, 118, 74)
FLESH = (255, 253, 249)  # magpie white
DRINK = (255, 214, 170)
STRAW_STRIPE = (236, 92, 74)  # the shirt's coral
UMBRELLA = (246, 184, 41)  # --sun
# Fronds: angle (degrees, y down, 0 points right), length, droop, and whether it hangs
# behind the coconuts.
FRONDS = [
    (-64.0, 200.0, 0.3, True),
    (208.0, 220.0, 0.5, True),
    (162.0, 250.0, 0.55, False),
    (236.0, 200.0, 0.4, False),
    (-22.0, 230.0, 0.5, False),
    (28.0, 210.0, 0.6, False),
]

# `error`: the bird is stunned. DIZZY stars circle the crown on a flat ellipse
# (centre and radii in source px), drawn in front of the head and carried by it.
DIZZY = 3
DIZZY_C = (414.0, 162.0)
DIZZY_R = (136.0, 24.0)
DIZZY_STAR = 88  # a star's size across, source px
DIZZY_COLOR = (255, 253, 249)  # magpie white: reads on the warm error sky and the black head

# `waiting`: time passes while the bird waits. A sun and then a moon cross the sky
# behind it, each rising off the horizon behind its back, arcing over its head and
# sinking in front of its beak; the bird's eye follows them. In source px: where a
# body rises and sets, and the top of its arc. The arc stays inside the canvas, which
# is smaller than the 84px panel disc, so a body never shows the canvas's straight edge.
# A flat, gentle arc: the bodies drift across rather than leap over the bird.
SKY_RISE = (790.0, 450.0)
SKY_SET = (100.0, 450.0)
SKY_TOP_Y = 118.0
SUN_R = 58  # the sun's disc, source px
SUN_RAY = (78, 98)  # its rays run from this radius to this one
MOON_R = 58
SKY_COLOR = (255, 253, 249)  # magpie white, sun and moon alike


def P(sx: float, sy: float) -> tuple[float, float]:
    """Source pixel -> skeleton coordinates (y up)."""
    return (round((sx - ORIGIN[0]) * S, 2), round((ORIGIN[1] - sy) * S, 2))


# --------------------------------------------------------------------------- bones
# name: (parent, world position in source px). Setup pose has no rotation/scale,
# so a bone's local position is simply world - parent world.
BONES: dict[str, tuple[str | None, tuple[float, float]]] = {
    "root": (None, ORIGIN),
    "bird": ("root", ORIGIN),  # hop and crouch
    "body": ("bird", (450, 650)),  # hips: lean, breathe, ruffle
    "head": ("body", (372, 292)),  # the head disc's own centre, so it turns seamlessly
    "eye": ("head", (348, 256)),
    "pupil": ("eye", (345, 255)),
    "jaw": ("head", (268, 274)),  # lower beak, hinged at its base
    "wing": ("body", (410, 372)),  # shoulder
    # Hinged at the wing tip, where the tail's outer edge meets the wing, so a
    # flick never shows a step there; the root's other end swings under the body.
    "tail": ("body", (770, 628)),
    "leg-front": ("bird", tuple(parts["leg-front"]["hip"])),
    "leg-back": ("bird", tuple(parts["leg-back"]["hip"])),
    "shadow": ("root", (470, 800)),
    # Props hang off the root so they stay put while the bird hops.
    # The worm hole, just in front of the toes and inside the stage disc's circle.
    "dirt": ("root", HOLE),
    # Worm segments, bottom to top. Each is keyed to its place on the worm's curve
    # and points up its local y axis.
    **{f"worm{i + 1}": ("root", HOLE) for i in range(WORM_SEGS)},
    "crumb1": ("root", HOLE),
    "crumb2": ("root", HOLE),
    # Sun and moon: keyed along the sky arc, relative to its top.
    "sun": ("root", ((SKY_RISE[0] + SKY_SET[0]) / 2, SKY_TOP_Y)),
    "moon": ("root", ((SKY_RISE[0] + SKY_SET[0]) / 2, SKY_TOP_Y)),
    # Dizzy stars: each is keyed around the orbit, which sits on the crown.
    **{f"dizzy{i + 1}": ("head", DIZZY_C) for i in range(DIZZY)},
    # The beach: a coconut drink in front of the beak, a palm tree swaying from its foot.
    "drink": ("root", DRINK_AT),
    "palm": ("root", PALM_BASE),
    "crown": ("palm", PALM_CROWN),
    **{f"frond{i + 1}": ("crown", PALM_CROWN) for i in range(len(FRONDS))},
    # Celebration sparkles: a ring around the face, which is what `celebrate` zooms in on.
    **{f"spark{i + 1}": ("root", at) for i, at in enumerate(SPARKS)},
}

# Draw order, back to front: slot -> (bone, setup attachment or None, attachments).
SLOTS: list[tuple[str, str, str | None, list[str]]] = [
    # The waiting sky, behind the whole bird.
    ("sun", "sun", None, ["sun"]),
    ("moon", "moon", None, ["moon"]),
    ("shadow", "shadow", "shadow", ["shadow"]),
    # The palm, behind the bird: trunk, back fronds, coconuts, front fronds.
    ("palm", "palm", None, ["palm"]),
    *[(f"frond{i + 1}",) * 2 + (None, [f"frond{i + 1}"]) for i, f in enumerate(FRONDS) if f[3]],
    ("coconuts", "crown", None, ["coconuts"]),
    *[(f"frond{i + 1}",) * 2 + (None, [f"frond{i + 1}"]) for i, f in enumerate(FRONDS) if not f[3]],
    ("tail", "tail", "tail", ["tail"]),
    ("leg-back", "leg-back", "leg-back", ["leg-back"]),
    ("leg-front", "leg-front", "leg-front", ["leg-front"]),
    ("body", "body", "body", ["body"]),
    ("shirt", "body", None, ["shirt"]),
    ("drink", "drink", None, ["drink"]),
    # The worm runs from inside the hole to under the beak: the hole is drawn behind
    # it and the mound's front lip in front, so it comes out of the ground.
    ("dirt", "dirt", None, ["dirt"]),
    *[(f"worm{i + 1}", f"worm{i + 1}", None, ["worm"]) for i in range(WORM_SEGS)],
    ("dirt-lip", "dirt", None, ["dirt-lip"]),
    ("crumb1", "crumb1", None, ["crumb"]),
    ("crumb2", "crumb2", None, ["crumb"]),
    ("head", "head", "head", ["head"]),
    ("eye", "eye", "eye", ["eye", "eye-happy", "eye-x"]),
    ("pupil", "pupil", "pupil", ["pupil"]),
    ("beak-lower", "jaw", "beak-lower", ["beak-lower"]),
    ("beak-upper", "head", "beak-upper", ["beak-upper"]),
    ("wing", "wing", "wing", ["wing"]),
    ("sleeve", "wing", None, ["sleeve"]),
    *[(f"dizzy{i + 1}", f"dizzy{i + 1}", None, ["star"]) for i in range(DIZZY)],
    *[(f"spark{i + 1}", f"spark{i + 1}", None, ["sparkle"]) for i in range(len(SPARKS))],
]

# Props are centred on their bone; their setup rotation (degrees) gives them a
# hand-placed tilt.
PROP_ROTATION = {"paper": 6.0, "sparkle": 0.0}


def make_shadow() -> None:
    """A soft flat ground shadow, drawn in the same flat style as the art."""
    w, h, ss = 240, 26, 4
    im = Image.new("L", (int(w * S * ss), int(h * S * ss)), 0)
    ImageDraw.Draw(im).ellipse((0, 0, im.width - 1, im.height - 1), fill=255)
    im = im.resize((int(w * S), int(h * S)), Image.Resampling.BOX)
    rgba = Image.new("RGBA", im.size, (22, 22, 26, 0))
    rgba.putalpha(im.point(lambda v: v * 30 // 255))  # ~12% ink
    rgba.save(PARTS / "shadow.png", optimize=True)
    parts["shadow"] = {"x": 0.0, "y": 0.0, "w": im.width, "h": im.height, "prop": True}


# Worm and dirt, in source px. The worm is WORM_SEGS overlapping round-ended segments
# laid along a curve, so it can sag and wriggle when slack and pull straight when taut.
WORM_W = 54
WORM_SEG = 92  # one segment's length, end centre to end centre, unstretched
WORM_SUNK = 30  # how far the worm's base reaches down into the hole, below its centre
DIRT_W, DIRT_H = 168, 70
HOLE_W, HOLE_H = 76, 26
HOLE_DY = 22  # hole centre below the mound's top
CRUMB = 18


def _flat(mask: Image.Image, color: Color) -> Image.Image:
    rgba = Image.new("RGBA", mask.size, (*color, 0))
    rgba.putalpha(mask)
    return rgba


def _save_prop(name: str, im: Image.Image, ss: int, **extra) -> None:
    im = im.resize((round(im.width / ss), round(im.height / ss)), Image.Resampling.LANCZOS)
    im.save(PARTS / f"{name}.png", optimize=True)
    parts[name] = {"x": 0.0, "y": 0.0, "w": im.width, "h": im.height, "prop": True, **extra}


def make_worm() -> None:
    """One worm segment: a fat pink capsule, vertical, with two darker rings.
    The segments overlap end over end, so the joins are hidden in the round ends."""
    ss = 4
    k = S * ss
    w, h = round(WORM_W * k), round((WORM_SEG + WORM_W) * k)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=w // 2, fill=255)
    im = _flat(mask, WORM)
    rings = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(rings)
    band = round(6 * k)
    for y in (WORM_W / 2 + WORM_SEG * 0.3, WORM_W / 2 + WORM_SEG * 0.72):
        d.rectangle((0, round(y * k), w, round(y * k) + band), fill=255)
    rings = Image.composite(rings, Image.new("L", (w, h), 0), mask)
    im.alpha_composite(_flat(rings, WORM_RING))
    _save_prop("worm", im, ss)


def make_dirt() -> None:
    """A mound of dirt with a dark hole in its top, and the mound's front lip alone.

    The lip is drawn in front of the worm and the full mound behind it, so the worm
    disappears at the hole's front rim. Both images share one size and origin.
    """
    ss = 4
    k = S * ss
    w, h = round(DIRT_W * k), round(DIRT_H * k)
    dome = Image.new("L", (w, h), 0)
    # A low dome: the top half of an ellipse, flat on the ground.
    ImageDraw.Draw(dome).ellipse((0, 0, w - 1, 2 * h - 1), fill=255)
    hx0, hx1 = (DIRT_W - HOLE_W) / 2 * k, (DIRT_W + HOLE_W) / 2 * k
    hy0, hy1 = (HOLE_DY - HOLE_H / 2) * k, (HOLE_DY + HOLE_H / 2) * k
    hole = Image.new("L", (w, h), 0)
    ImageDraw.Draw(hole).ellipse((hx0, hy0, hx1, hy1), fill=255)
    full = _flat(dome, DIRT)
    full.alpha_composite(_flat(hole, DIRT_DARK))
    # A few lumps of darker soil on the mound's face.
    lumps = Image.new("L", (w, h), 0)
    ld = ImageDraw.Draw(lumps)
    for cx, cy, r in ((40, 50, 7), (122, 46, 6), (84, 58, 5)):
        ld.ellipse(((cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k), fill=255)
    full.alpha_composite(_flat(lumps, DIRT_DARK))
    # The lip: everything below the hole's centre line that is not the hole itself.
    cut = Image.new("L", (w, h), 0)
    cd = ImageDraw.Draw(cut)
    cd.rectangle((0, HOLE_DY * k, w, h), fill=255)
    cd.ellipse((hx0, hy0, hx1, hy1), fill=0)
    lip = full.copy()
    lip.putalpha(Image.composite(full.getchannel("A"), Image.new("L", (w, h), 0), cut))
    # The hole's centre sits on the bone: offset the images (source px, y down).
    dy = DIRT_H / 2 - HOLE_DY
    _save_prop("dirt", full, ss, offset=(0.0, dy))
    _save_prop("dirt-lip", lip, ss, offset=(0.0, dy))

    c = round(CRUMB * k)
    crumb = Image.new("L", (c, c), 0)
    ImageDraw.Draw(crumb).ellipse((0, 0, c - 1, c - 1), fill=255)
    _save_prop("crumb", _flat(crumb, DIRT), ss)


def make_star() -> None:
    """A dizzy star: a plump five-pointed star with softened points, flat like the art."""
    ss = 4
    k = S * ss
    size = round(DIZZY_STAR * k)
    c = size / 2
    outer, inner = c * 0.92, c * 0.48
    cy = c * 1.06  # a five-pointed star's middle sits below its box's centre
    pts = []
    for i in range(10):
        r = outer if i % 2 == 0 else inner
        a = math.radians(-90 + 36 * i)
        pts.append((c + r * math.cos(a), cy + r * math.sin(a)))
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.polygon(pts, fill=255)
    tip = c * 0.13
    for x, y in pts[::2]:
        x, y = c + (x - c) * 0.88, cy + (y - cy) * 0.88
        d.ellipse((x - tip, y - tip, x + tip, y + tip), fill=255)
    _save_prop("star", _flat(mask, DIZZY_COLOR), ss)


def make_sky() -> None:
    """The waiting sky's sun (a disc with eight round-ended rays) and moon (a
    crescent), flat like the art."""
    ss = 4
    k = S * ss
    size = round(2 * SUN_RAY[1] * k) + 4
    c = size / 2
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    r = SUN_R * k
    d.ellipse((c - r, c - r, c + r, c + r), fill=255)
    w = 18 * k
    for i in range(8):
        a = math.radians(22.5 + 45 * i)
        (x0, y0), (x1, y1) = ((c + q * k * math.cos(a), c + q * k * math.sin(a)) for q in SUN_RAY)
        d.line((x0, y0, x1, y1), fill=255, width=round(w))
        for x, y in ((x0, y0), (x1, y1)):
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)
    _save_prop("sun", _flat(mask, SKY_COLOR), ss)

    size = round(2 * MOON_R * k) + 4
    c = size / 2
    r = MOON_R * k
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((c - r, c - r, c + r, c + r), fill=255)
    # Bite out the right side: a crescent lit on its left, toward where it is heading.
    bx, by = c + 0.62 * r, c - 0.34 * r
    d.ellipse((bx - r * 0.78, by - r * 0.78, bx + r * 0.78, by + r * 0.78), fill=0)
    _save_prop("moon", _flat(mask, SKY_COLOR), ss)


class Sketch:
    """A flat prop drawn in source px around its bone (y down), shapes painted in order.
    Saved with its image centre's offset from the bone, so it can hang off any point."""

    def __init__(self, box: tuple[float, float, float, float], ss: int = 4) -> None:
        self.x0, self.y0, x1, y1 = box
        self.box, self.ss, self.k = box, ss, S * ss
        size = (round((x1 - self.x0) * self.k), round((y1 - self.y0) * self.k))
        self.im = Image.new("RGBA", size, (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def p(self, x: float, y: float) -> tuple[float, float]:
        return ((x - self.x0) * self.k, (y - self.y0) * self.k)

    def poly(self, pts: list[Point], color: Color) -> None:
        self.d.polygon([self.p(*q) for q in pts], fill=(*color, 255))

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, color: Color) -> None:
        self.d.ellipse((*self.p(cx - rx, cy - ry), *self.p(cx + rx, cy + ry)), fill=(*color, 255))

    def line(self, a: Point, b: Point, width: float, color: Color) -> None:
        """A straight stroke with round ends."""
        self.d.line((*self.p(*a), *self.p(*b)), fill=(*color, 255), width=round(width * self.k))
        for q in (a, b):
            self.ellipse(*q, width / 2, width / 2, color)

    def save(self, name: str) -> None:
        x0, y0, x1, y1 = self.box
        # Resize premultiplied, so the edges between flat colours and nothing stay clean.
        im = self.im.convert("RGBa")
        size = (round(im.width / self.ss), round(im.height / self.ss))
        im = im.resize(size, Image.Resampling.BOX)
        im = im.convert("RGBA")
        im.save(PARTS / f"{name}.png", optimize=True)
        parts[name] = {
            "x": 0.0, "y": 0.0, "w": im.width, "h": im.height, "prop": True,
            "offset": ((x0 + x1) / 2, (y0 + y1) / 2),
        }


def make_palm() -> None:
    """The weekend palm: a curved, ringed trunk from below the disc to the crown, a
    cluster of coconuts and six notched fronds that each sway from the crown."""
    bx, by = PALM_BASE
    cx, cy = PALM_CROWN
    # The trunk, drawn relative to its foot: a gentle S, leaning out to the right.
    spine = ((0.0, 0.0), (40.0, -250.0), (-30.0, -480.0), (cx - bx, cy - by))
    sk = Sketch((-120.0, cy - by - 40, 110.0, 20.0))
    n = 14
    for i in range(n):
        (ax, ay), (qx, qy) = cubic(spine, i / n), cubic(spine, (i + 1) / n)
        w0, w1 = 33 - 11 * i / n, 33 - 11 * (i + 1) / n
        ux, uy = qx - ax, qy - ay
        ln = math.hypot(ux, uy)
        nx, ny = -uy / ln, ux / ln
        # Each segment flares at its top, so the trunk reads as stacked rings.
        top = (qx + ux * 0.12, qy + uy * 0.12)
        sk.poly(
            [(ax + nx * w0, ay + ny * w0), (top[0] + nx * (w1 + 6), top[1] + ny * (w1 + 6)),
             (top[0] - nx * (w1 + 6), top[1] - ny * (w1 + 6)), (ax - nx * w0, ay - ny * w0)],
            TRUNK if i % 2 else TRUNK_DARK,
        )
    sk.save("palm")

    for i, (ang, length, droop, back) in enumerate(FRONDS):
        a = math.radians(ang)
        ca, sa = math.cos(a), math.sin(a)
        pts_top, pts_bot = [], []
        steps = 40
        for j in range(steps + 1):
            u = j / steps
            # Along the frond, curving down (screen y) toward its tip.
            x, y = ca * length * u, sa * length * u + droop * length * u * u
            dx = ca * length
            dy = sa * length + 2 * droop * length * u
            ln = math.hypot(dx, dy)
            nx, ny = -dy / ln, dx / ln
            w = 34 * math.sin(math.pi * min(1.0, u * 1.08)) ** 0.7 if u > 0 else 0.0
            # Leaflets: a sawtooth on both edges, so the frond reads as a palm leaf.
            if 0.15 < u < 0.97:
                w *= 0.55 + 0.45 * ((j % 4) / 3)
            pts_top.append((x + nx * w, y + ny * w))
            pts_bot.append((x - nx * w * 0.8, y - ny * w * 0.8))
        pts = pts_top + pts_bot[::-1]
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        sk = Sketch((min(xs) - 4, min(ys) - 4, max(xs) + 4, max(ys) + 4))
        sk.poly(pts, FROND_DARK if back else FROND)
        sk.save(f"frond{i + 1}")

    sk = Sketch((-60.0, -40.0, 60.0, 80.0))
    for x, y in ((-24.0, 18.0), (24.0, 22.0), (0.0, 44.0)):
        sk.ellipse(x, y, 26, 26, SHELL)
        sk.ellipse(x - 8, y - 8, 7, 7, SHELL_DARK)
    sk.save("coconuts")


def straw_top() -> Point:
    """Source px, relative to the drink's bone, where the beak's grip lands in SIP_POSE."""
    body, head, crouch = SIP_POSE
    bones = {
        "body": {"rotate": keys1([(0, body)]), "translate": keys2([(0, 0, crouch)])},
        "head": {"rotate": keys1([(0, head)])},
    }
    x, y = world_point(bones, 0, "head", GRIP)
    return (x / S + ORIGIN[0] - DRINK_AT[0], ORIGIN[1] - y / S - DRINK_AT[1])


def make_drink() -> None:
    """A coconut drink: a brown shell, its top sliced off to show the white flesh and the
    drink, a striped straw up to where the beak sips, and a little sun umbrella."""
    r = COCONUT_R
    cut = 0.42 * r  # the slice, above the shell's centre
    tx, ty = straw_top()
    sk = Sketch((min(tx, -180.0) - 10, ty - 20, r + 10, 6.0))
    sy0 = -r  # the shell's centre, the bone sits on the ground under it
    # The umbrella, leaning out to the left behind the straw.
    stick_top = (-112.0, -178.0)
    sk.line((-10.0, sy0 - cut + 4), stick_top, 6, FLESH)
    ux, uy = stick_top[0] + 10, stick_top[1] - 4
    tilt = math.radians(-24)
    canopy = []
    for j in range(21):
        a = math.pi * j / 20
        x, y = -52 * math.cos(a), -26 * math.sin(a)
        ct, st = math.cos(tilt), math.sin(tilt)
        canopy.append((ux + x * ct - y * st, uy + x * st + y * ct))
    sk.poly(canopy, UMBRELLA)
    for j in (5, 15):  # two white panels
        sk.poly([(ux, uy), canopy[j - 2], canopy[j], canopy[j + 2]], FLESH)
    # The straw: from inside the opening up to the beak, with coral stripes.
    base = (8.0, sy0 - cut)
    sk.line(base, (tx, ty), 13, FLESH)
    for j in range(1, 8):
        u = j / 8
        q = (base[0] + (tx - base[0]) * u, base[1] + (ty - base[1]) * u)
        ln = math.hypot(tx - base[0], ty - base[1])
        ex, ey = (tx - base[0]) / ln * 7, (ty - base[1]) / ln * 7
        if j % 2:
            sk.line((q[0] - ex, q[1] - ey), (q[0] + ex, q[1] + ey), 13, STRAW_STRIPE)
    # The shell: a circle with its top sliced off, in front of the straw's foot.
    half = math.sqrt(r * r - cut * cut)
    shell = []
    for j in range(41):
        a = math.asin(-cut / r) + (math.pi + 2 * math.asin(cut / r)) * j / 40
        shell.append((r * math.cos(a), sy0 + r * math.sin(a)))
    sk.poly(shell, SHELL)
    for x, y in ((-26.0, -30.0), (14.0, -20.0), (30.0, -46.0)):
        sk.ellipse(x, y, 4, 4, SHELL_DARK)
    sk.ellipse(0, sy0 - cut, half, 12, FLESH)
    sk.ellipse(2, sy0 - cut + 1, half - 10, 7, DRINK)
    # The straw again, just above the drink, so it dips into it rather than ending behind the rim.
    foot = (8.0, sy0 - cut + 2)
    sk.line(foot, (foot[0] + (tx - foot[0]) * 0.12, foot[1] + (ty - foot[1]) * 0.12), 13, FLESH)
    sk.save("drink")


# --------------------------------------------------------------------------- atlas
def pack_atlas(names: list[str]) -> tuple[Image.Image, dict[str, tuple[int, int, int, int]]]:
    """Shelf-pack the part images (tallest first) into one page."""
    pad, width = 2, 512
    imgs = {n: Image.open(PARTS / f"{n}.png") for n in names}
    order = sorted(names, key=lambda n: (-imgs[n].height, n))
    x = y = shelf = pad
    rects: dict[str, tuple[int, int, int, int]] = {}
    for n in order:
        im = imgs[n]
        if x + im.width + pad > width:
            x, y, shelf = pad, y + shelf + pad, 0
        rects[n] = (x, y, im.width, im.height)
        x += im.width + pad
        shelf = max(shelf, im.height)
    height = y + shelf + pad
    page = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for n, (rx, ry, _, _) in rects.items():
        page.alpha_composite(imgs[n], (rx, ry))
    return page, rects


def atlas_text(page: Image.Image, rects: dict[str, tuple[int, int, int, int]]) -> str:
    lines = ["magpie.png", f"size:{page.width},{page.height}", "filter:Linear,Linear"]
    for n in sorted(rects):
        x, y, w, h = rects[n]
        lines += [n, f"bounds:{x},{y},{w},{h}"]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- skeleton
def bone_json() -> list[dict]:
    out = []
    for name, (parent, world) in BONES.items():
        b: dict = {"name": name}
        if parent:
            b["parent"] = parent
            pw = BONES[parent][1]
            x, y = (world[0] - pw[0]) * S, (pw[1] - world[1]) * S
            if round(x, 2):
                b["x"] = round(x, 2)
            if round(y, 2):
                b["y"] = round(y, 2)
        out.append(b)
    return out


def attachment(name: str, bone: str) -> dict:
    p = parts[name]
    a: dict = {"width": p["w"], "height": p["h"]}
    if p.get("prop"):
        rot = PROP_ROTATION.get(name, 0.0)
        if rot:
            a["rotation"] = rot
        if name == "worm":
            # The lower end's centre on the bone, the upper end's WORM_SEG up its y axis.
            a["y"] = round(WORM_SEG * S / 2, 2)
        elif "offset" in p:
            ox, oy = p["offset"]
            if ox:
                a["x"] = round(ox * S, 2)
            a["y"] = round(-oy * S, 2)
        return a
    # Placed where the part sits in the master art.
    cx = p["x"] + p["w"] / S / 2
    cy = p["y"] + p["h"] / S / 2
    bx, by = BONES[bone][1]
    a["x"] = round((cx - bx) * S, 2)
    a["y"] = round((by - cy) * S, 2)
    return a


# --------------------------------------------------------------------------- curves
# Cubic bezier easings, as (x1, y1, x2, y2) on the unit square.
EASE = {
    "inout": (0.45, 0.0, 0.55, 1.0),
    "out": (0.16, 1.0, 0.3, 1.0),  # --ease-out
    "in": (0.55, 0.0, 0.9, 0.4),
    "spring": (0.34, 1.4, 0.64, 1.0),  # --ease-spring
}


def curve(t0: float, v0: float, t1: float, v1: float, ease: str) -> list[float]:
    """Spine 4 bezier: control points in absolute time/value units."""
    x1, y1, x2, y2 = EASE[ease]
    dt, dv = t1 - t0, v1 - v0
    return [
        round(t0 + x1 * dt, 4),
        round(v0 + y1 * dv, 4),
        round(t0 + x2 * dt, 4),
        round(v0 + y2 * dv, 4),
    ]


def keys1(frames: list[tuple], field: str = "value") -> list[dict]:
    """[(time, value, ease?), ...] -> a one-value Spine timeline (rotate)."""
    out = []
    for i, f in enumerate(frames):
        t, v = f[0], f[1]
        k: dict = {"time": round(t, 4), field: v}
        ease = f[2] if len(f) > 2 else "inout"
        if i + 1 < len(frames):
            nt, nv = frames[i + 1][0], frames[i + 1][1]
            if ease == "stepped":
                k["curve"] = "stepped"
            elif ease != "linear":
                k["curve"] = curve(t, v, nt, nv, ease)
        out.append(k)
    return out


def keys2(frames: list[tuple], fx: str = "x", fy: str = "y") -> list[dict]:
    """[(time, x, y, ease?), ...] -> a two-value timeline (translate, scale)."""
    out = []
    for i, f in enumerate(frames):
        t, x, y = f[0], f[1], f[2]
        k: dict = {"time": round(t, 4), fx: x, fy: y}
        ease = f[3] if len(f) > 3 else "inout"
        if i + 1 < len(frames):
            nt, nx, ny = frames[i + 1][0], frames[i + 1][1], frames[i + 1][2]
            if ease == "stepped":
                k["curve"] = "stepped"
            elif ease != "linear":
                k["curve"] = curve(t, x, nt, nx, ease) + curve(t, y, nt, ny, ease)
        out.append(k)
    return out


def sample(keys: list[dict], t: float, fields: tuple[str, ...]) -> list[float]:
    """A timeline's values at time t, solved the way the player does (spine/pose.ts)."""
    vals = lambda k: [k[f] for f in fields]  # noqa: E731
    if t <= keys[0]["time"] or len(keys) == 1:
        return vals(keys[0])
    if t >= keys[-1]["time"]:
        return vals(keys[-1])
    i = 0
    while keys[i + 1]["time"] <= t:
        i += 1
    a, b = keys[i], keys[i + 1]
    t0, t1 = a["time"], b["time"]
    c = a.get("curve")
    out = []
    for j, f in enumerate(fields):
        v0, v1 = a[f], b[f]
        if c == "stepped":
            out.append(v0)
        elif c is None:
            out.append(v0 + (v1 - v0) * (t - t0) / (t1 - t0))
        else:
            cx1, cy1, cx2, cy2 = c[j * 4 : j * 4 + 4]
            lo, hi = 0.0, 1.0
            for _ in range(30):
                s = (lo + hi) / 2
                u = 1 - s
                x = u**3 * t0 + 3 * u * u * s * cx1 + 3 * u * s * s * cx2 + s**3 * t1
                lo, hi = (s, hi) if x < t else (lo, s)
            s = (lo + hi) / 2
            u = 1 - s
            out.append(u**3 * v0 + 3 * u * u * s * cy1 + 3 * u * s * s * cy2 + s**3 * v1)
    return out


def world_point(bones: dict, t: float, bone: str, src: tuple[float, float]) -> tuple[float, float]:
    """Skeleton position of a source pixel carried by `bone`, under an animation's
    rotate and translate timelines at time t (no scale on the chain)."""
    chain = []
    b: str | None = bone
    while b:
        chain.append(b)
        b = BONES[b][0]
    a_, b_, c_, d_, x_, y_ = 1.0, 0.0, 0.0, 1.0, 0.0, 0.0
    for name in reversed(chain):
        parent, w = BONES[name]
        pw = BONES[parent][1] if parent else w  # the root sits at the skeleton origin
        lx, ly = (w[0] - pw[0]) * S, (pw[1] - w[1]) * S
        tl = bones.get(name, {})
        if "translate" in tl:
            dx, dy = sample(tl["translate"], t, ("x", "y"))
            lx, ly = lx + dx, ly + dy
        r = math.radians(sample(tl["rotate"], t, ("value",))[0] if "rotate" in tl else 0.0)
        cs, sn = math.cos(r), math.sin(r)
        a_, b_, c_, d_, x_, y_ = (
            a_ * cs + b_ * sn,
            -a_ * sn + b_ * cs,
            c_ * cs + d_ * sn,
            -c_ * sn + d_ * cs,
            a_ * lx + b_ * ly + x_,
            c_ * lx + d_ * ly + y_,
        )
    w = BONES[bone][1]
    lx, ly = (src[0] - w[0]) * S, (w[1] - src[1]) * S
    return (a_ * lx + b_ * ly + x_, c_ * lx + d_ * ly + y_)


Point = tuple[float, float]
Color = tuple[int, int, int]


def cubic(pts: tuple[Point, Point, Point, Point], u: float) -> Point:
    """A point on a cubic bezier (p0, c1, c2, p3) at parameter u."""
    p0, c1, c2, p3 = pts
    v = 1 - u
    return (
        v**3 * p0[0] + 3 * v * v * u * c1[0] + 3 * v * u * u * c2[0] + u**3 * p3[0],
        v**3 * p0[1] + 3 * v * v * u * c1[1] + 3 * v * u * u * c2[1] + u**3 * p3[1],
    )


def show(slot_att: dict[str, str | None], t: float = 0.0) -> dict:
    return {s: {"attachment": [{"time": t, "name": a}]} for s, a in slot_att.items()}


# --------------------------------------------------------------------------- animations
def anim_idle() -> dict:
    """Slow breath, a glance up, an occasional tail flick."""
    d = 4.0
    return {
        "bones": {
            "body": {
                "scale": keys2([(0, 1, 1), (2.0, 0.99, 1.025), (d, 1, 1)]),
            },
            "head": {
                "rotate": keys1([(0, 0), (0.9, 0), (1.3, -4), (2.0, -4), (2.4, 0), (d, 0)]),
            },
            "pupil": {
                "translate": keys2(
                    [(0, 0, 0), (0.9, 0, 0), (1.3, 1, 1.5), (2.0, 1, 1.5), (2.4, 0, 0), (d, 0, 0)]
                ),
            },
            "tail": {
                "rotate": keys1(
                    [(0, 0), (2.8, 0, "out"), (2.95, 9, "inout"), (3.15, -3), (3.45, 0), (d, 0)]
                ),
            },
        }
    }


def anim_blink() -> dict:
    """Overlay track: a quick blink every few seconds (eye squashes to a line)."""
    return {
        "bones": {
            "eye": {
                "scale": keys2(
                    [
                        (0, 1, 1),
                        (3.9, 1, 1, "in"),
                        (3.98, 1, 0.12, "out"),
                        (4.12, 1, 1),
                        (4.6, 1, 1),
                    ]
                ),
            }
        }
    }


WORKING_TUG = 0.8  # a frame of `working` with the worm pulled taut (the reduced-motion still)


def anim_working() -> dict:
    """Pulls a worm out of the ground: bends down and bites, yanks back so the worm
    stretches taut, gives a little as the worm resists, yanks again harder, then
    dips back down for a new grip. The worm is keyed from the beak, so it always
    stays in it."""
    d = 2.2
    # Bend down (0), bite (0.3), yank (0.7), hold, give (1.1), yank harder (1.55), hold, dip.
    body = [
        (0, 18),
        (0.22, 20),
        (0.34, 20, "out"),
        (0.7, -6),
        (0.9, -4),
        (1.1, 6),
        (1.2, 6, "out"),
        (1.55, -9),
        (1.8, -7),
        (d, 18),
    ]
    head = [
        (0, 46),
        (0.22, 52),
        (0.34, 52, "out"),
        (0.7, 26),
        (0.9, 28),
        (1.1, 40),
        (1.2, 40, "out"),
        (1.55, 22),
        (1.8, 24),
        (d, 46),
    ]
    # Crouch while bent over, straighten for the yank (skeleton units).
    crouch = [
        (0, 0, -9),
        (0.34, 0, -10, "out"),
        (0.7, 0, 0),
        (1.1, 0, -5),
        (1.2, 0, -5, "out"),
        (1.55, 0, 0),
        (1.8, 0, 0),
        (d, 0, -9),
    ]
    bones: dict = {
        "body": {"rotate": keys1(body), "translate": keys2(crouch)},
        "head": {"rotate": keys1(head)},
        # Open to grab, snap shut on the bite, open again for the next grip.
        "jaw": {
            "rotate": keys1([(0, 14), (0.22, 14), (0.3, 0, "out"), (1.9, 0), (2.1, 14), (d, 14)])
        },
        "pupil": {"translate": keys2([(0, -2.5, -2.5), (d, -2.5, -2.5)])},
        # Wings flare and the tail flicks with each yank: effort.
        "wing": {
            "rotate": keys1(
                [
                    (0, 0),
                    (0.36, 0),
                    (0.62, 6, "out"),
                    (0.95, 2),
                    (1.25, 1),
                    (1.5, 7, "out"),
                    (1.85, 2),
                    (d, 0),
                ]
            )
        },
        "tail": {
            "rotate": keys1(
                [
                    (0, 0),
                    (0.36, 0),
                    (0.7, -3, "out"),
                    (1.1, 0),
                    (1.55, -3, "out"),
                    (1.85, 0),
                    (d, 0),
                ]
            )
        },
        # The mound heaves as the worm is dragged up through it.
        "dirt": {
            "scale": keys2(
                [
                    (0, 1, 1),
                    (0.36, 1, 1),
                    (0.6, 1.06, 1.14, "out"),
                    (0.95, 1, 1),
                    (1.3, 1, 1),
                    (1.5, 1.08, 1.18, "out"),
                    (1.9, 1, 1),
                    (d, 1, 1),
                ]
            )
        },
    }

    def crumb(t0: float, dx: float) -> dict:
        """A clod flicked out of the hole by a yank: up, over, gone."""
        return {
            "translate": keys2(
                [
                    (0, 0, 0),
                    (t0, 0, 0, "out"),
                    (t0 + 0.18, dx * 0.6, 30, "in"),
                    (t0 + 0.42, dx, 8),
                    (d, dx, 8),
                ]
            ),
            "scale": keys2(
                [
                    (0, 0, 0),
                    (t0, 0, 0, "stepped"),
                    (t0 + 0.01, 1, 1),
                    (t0 + 0.3, 1, 1, "in"),
                    (t0 + 0.42, 0, 0),
                    (d, 0, 0),
                ]
            ),
        }

    bones["crumb1"] = crumb(0.42, -26)
    bones["crumb2"] = crumb(1.3, 22)

    # The worm: from inside the hole to the grip in the beak, sampled at 30fps from
    # the bird's own timelines so it never leaves the beak. When the beak is closer
    # than the worm is long, the slack bows out as an arc that wriggles; when it is
    # further, the worm pulls straight, stretches and thins.
    hole = P(*HOLE)
    seg = WORM_SEG * S
    length = WORM_SEGS * seg
    # The tip end stops short of the grip, so its round end sits inside the beak.
    tuck = -0.4 * WORM_W * S
    keyed: list[dict[str, list]] = [
        {"translate": [], "rotate": [], "scale": []} for _ in range(WORM_SEGS)
    ]
    n = round(d * 30)
    for i in range(n + 1):
        t = d * i / n
        gx, gy = world_point(bones, t, "head", GRIP)
        cx, cy = gx - hole[0], gy - hole[1]
        dist = math.hypot(cx, cy)
        ux, uy = cx / dist, cy / dist
        p0 = (hole[0] - ux * WORM_SUNK * S, hole[1] - uy * WORM_SUNK * S)
        p3 = (gx + ux * tuck, gy + uy * tuck)
        chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
        # Height of an arc of this length over this chord, then the cubic's control
        # offsets for it, bowing away from the bird, wriggling three times a loop.
        sag = math.sqrt(3 * chord * max(0.0, length - chord) / 8)
        wob = 0.35 * math.sin(2 * math.pi * 3 * t / d)
        o1, o2 = 4 / 3 * sag * (1 + wob), 4 / 3 * sag * (1 - wob)
        nx, ny = -uy, ux
        c1 = (p0[0] + (p3[0] - p0[0]) / 3 + nx * o1, p0[1] + (p3[1] - p0[1]) / 3 + ny * o1)
        c2 = (p0[0] + 2 * (p3[0] - p0[0]) / 3 + nx * o2, p0[1] + 2 * (p3[1] - p0[1]) / 3 + ny * o2)

        curve_pts = (p0, c1, c2, p3)
        thin = min(1.0, max(0.7, (length / chord) ** 0.5))
        tt = round(t, 4)
        for j in range(WORM_SEGS):
            a, b = cubic(curve_pts, j / WORM_SEGS), cubic(curve_pts, (j + 1) / WORM_SEGS)
            vx, vy = b[0] - a[0], b[1] - a[1]
            k = keyed[j]
            k["translate"].append(
                (tt, round(a[0] - hole[0], 2), round(a[1] - hole[1], 2), "linear")
            )
            k["rotate"].append((tt, round(math.degrees(math.atan2(-vx, vy)), 2), "linear"))
            k["scale"].append((tt, round(thin, 3), round(math.hypot(vx, vy) / seg, 3), "linear"))
    for j, k in enumerate(keyed):
        bones[f"worm{j + 1}"] = {
            "translate": keys2(k["translate"]),
            "rotate": keys1(k["rotate"]),
            "scale": keys2(k["scale"]),
        }

    worm = {f"worm{j + 1}": "worm" for j in range(WORM_SEGS)}
    return {
        "slots": show(
            {"dirt": "dirt", "dirt-lip": "dirt-lip", **worm, "crumb1": "crumb", "crumb2": "crumb"}
        ),
        "bones": bones,
    }


WAITING_CROSS = 2.4  # how long the sun, then the moon, takes to cross the sky (s)
WAITING_STILL = 0.8  # a frame of `waiting` with the sun up behind the head (reduced-motion still)


def anim_waiting() -> dict:
    """Waiting on the worker: time passes. A sun crosses the sky behind the bird, then a
    moon, each rising behind its back and setting in front of its beak. The bird cocks
    its head up at the sky with a springy bob, follows the sun and moon with its eye and
    taps a foot impatiently, once a crossing."""
    d = 2 * WAITING_CROSS
    n = round(WAITING_CROSS * 30)  # samples per crossing
    top = ((SKY_RISE[0] + SKY_SET[0]) / 2, SKY_TOP_Y)

    def on_arc(u: float) -> tuple[float, float]:
        """Source px at u (0 rising, 1 set) along the arc: linear across, parabolic up."""
        x = SKY_RISE[0] + (SKY_SET[0] - SKY_RISE[0]) * u
        y = SKY_TOP_Y + (SKY_RISE[1] - SKY_TOP_Y) * (2 * u - 1) ** 2
        return x, y

    def crossing(t0: float) -> tuple[dict, dict]:
        """Bone and slot timelines for one body crossing from t0 to t0 + WAITING_CROSS."""
        move, size, alpha = [], [], []
        for i in range(n + 1):
            u = i / n
            t = round(t0 + WAITING_CROSS * u, 4)
            x, y = on_arc(u)
            move.append((t, round((x - top[0]) * S, 2), round((top[1] - y) * S, 2), "linear"))
            # Grows as it climbs and shrinks as it sinks; fades in and out at the horizon.
            k = round(0.7 + 0.3 * math.sin(math.pi * u), 3)
            size.append((t, k, k, "linear"))
            alpha.append((t, min(1.0, u / 0.15, (1 - u) / 0.15)))
        # Out of sight for the other half of the loop.
        hold = [(0, *move[0][1:3], "stepped")] if t0 else []
        tail = [(d, *move[-1][1:3])] if t0 + WAITING_CROSS < d else []
        bone = {
            "translate": keys2(hold + move + tail),
            "scale": keys2([(0, 0.7, 0.7)] * bool(t0) + size + [(d, 0.7, 0.7)] * bool(tail)),
        }
        keyed = ([(0, 0.0)] if t0 else []) + alpha + ([(d, 0.0)] if tail else [])
        slot = {"rgba": [{"time": t, "color": f"ffffff{round(a * 255):02x}"} for t, a in keyed]}
        return bone, slot

    sun_bone, sun_slot = crossing(0)
    moon_bone, moon_slot = crossing(WAITING_CROSS)

    # The eye follows whichever body is up: back and low as it rises, up as it peaks,
    # forward as it sets, then a glance back for the next one.
    look = []
    for half in range(2):
        for i in range(n + 1):
            u = i / n
            t = round(half * WAITING_CROSS + WAITING_CROSS * u, 4)
            if half and not i:
                continue
            look.append((t, round(2.4 - 4.8 * u, 2), round(1.0 + 1.6 * (1 - (2 * u - 1) ** 2), 2), "linear"))

    def twice(frames: list[tuple]) -> list[tuple]:
        """One crossing's keys, played for the sun and again for the moon."""
        return frames[:-1] + [(t + WAITING_CROSS, *rest) for t, *rest in frames]

    return {
        "slots": {
            "sun": {"attachment": [{"time": 0, "name": "sun"}], **sun_slot},
            "moon": {"attachment": [{"time": 0, "name": "moon"}], **moon_slot},
        },
        "bones": {
            "sun": sun_bone,
            "moon": moon_bone,
            # Head up at the sky, cocking further with a spring twice a crossing.
            "head": {
                "rotate": keys1(
                    twice(
                        [
                            (0, -10),
                            (0.3, -10, "spring"),
                            (0.55, -19),
                            (1.0, -19),
                            (1.3, -10),
                            (1.5, -10, "spring"),
                            (1.75, -16),
                            (2.1, -16),
                            (WAITING_CROSS, -10),
                        ]
                    )
                )
            },
            "pupil": {"translate": keys2(look)},
            # A leaning-in sway with each cock of the head.
            "body": {
                "rotate": keys1(
                    twice([(0, -1), (0.55, -3), (1.3, -1), (1.75, -2.5), (WAITING_CROSS, -1)])
                ),
                "scale": keys2(twice([(0, 1, 1), (1.2, 0.99, 1.02), (WAITING_CROSS, 1, 1)])),
            },
            "tail": {
                "rotate": keys1(
                    twice([(0, 0), (0.45, 0, "out"), (0.6, 8), (0.8, -2), (1.0, 0), (WAITING_CROSS, 0)])
                )
            },
            # Tap, tap: the front foot swings forward twice.
            "leg-front": {
                "rotate": keys1(
                    twice(
                        [
                            (0, 0),
                            (1.5, 0, "out"),
                            (1.6, -9),
                            (1.7, 0, "out"),
                            (1.8, -9),
                            (1.9, 0),
                            (WAITING_CROSS, 0),
                        ]
                    )
                )
            },
        },
    }


ERROR_WOBBLE = 1.6  # one sway, left and back, of the stunned bird (s)
ERROR_STILL = 1.2  # a frame of `error` leaning back, stars over the crown (reduced-motion still)


def anim_error() -> dict:
    """Stunned: X for an eye and the beak hanging open, the bird sways on its feet
    like a punch-drunk boxer, each part a beat behind the one below it, while white
    stars circle its crown. Big shapes and slow motion, so it reads at 40px."""
    d = 2 * ERROR_WOBBLE
    n = 48  # samples per loop for the sampled waves

    def wave(amp: float, lag: float = 0.0, base: float = 0.0) -> list[dict]:
        """A sine sway of ERROR_WOBBLE period, `lag` seconds behind the bird's."""
        frames = []
        for i in range(n + 1):
            t = d * i / n
            v = base + amp * math.sin(2 * math.pi * (t - lag) / ERROR_WOBBLE)
            frames.append((round(t, 4), round(v, 2), "linear"))
        return keys1(frames)

    bones: dict = {
        # Sways on its feet (the bird bone is on the ground between them).
        "bird": {"rotate": wave(7)},
        # The body and head follow late, so the bird bends like a noodle.
        "body": {"rotate": wave(3, lag=0.18)},
        "head": {"rotate": wave(9, lag=0.36, base=7)},  # drooping, lolling
        # Wing and tail hang loose together, so the seam between them stays shut.
        "tail": {"rotate": wave(-1.5, lag=0.3, base=-4)},
        "wing": {"rotate": keys1([(0, -4), (d, -4)])},
        "jaw": {"rotate": keys1([(0, 12), (d, 12)])},  # beak hanging open
        # The X throbs a little at each end of the sway.
        "eye": {
            "scale": keys2([(i * d / 8, *((1.12, 1.12) if i % 2 else (1, 1))) for i in range(9)])
        },
    }
    # The stars go round the crown twice a loop, evenly spaced, bigger when they
    # pass in front of the head and smaller behind it, turning as they go.
    rx, ry = DIZZY_R[0] * S, DIZZY_R[1] * S
    for j in range(DIZZY):
        move, size, turn = [], [], []
        for i in range(n + 1):
            t = round(d * i / n, 4)
            a = 2 * math.pi * (2 * t / d + j / DIZZY)
            front = (1 + math.sin(a)) / 2  # 1 nearest the viewer, under the orbit's centre
            move.append((t, round(rx * math.cos(a), 2), round(-ry * math.sin(a), 2), "linear"))
            k = round(0.72 + 0.28 * front, 3)
            size.append((t, k, k, "linear"))
            turn.append((t, round(-720 * t / d + 360 * j / DIZZY, 2), "linear"))
        bones[f"dizzy{j + 1}"] = {
            "translate": keys2(move),
            "scale": keys2(size),
            "rotate": keys1(turn),
        }
    return {
        "slots": {
            **show({"eye": "eye-x", **{f"dizzy{j + 1}": "star" for j in range(DIZZY)}}),
            "pupil": {"attachment": [{"time": 0, "name": None}]},
        },
        "bones": bones,
    }


def zoom_keys(frames: list[tuple]) -> dict:
    """[(time, amount, ease?), ...] -> root scale and translate timelines that take
    the view from the whole bird (amount 0) to FACE_ZOOM on the face (amount 1).

    The face point travels in a straight line from FACE to FACE_AT while the view
    scales. Both values are affine in the amount, so the two timelines can share
    times and easing and the face stays on that line at every frame."""
    fx, fy = P(*FACE)
    cx, cy = P(*FACE_AT)
    scale, move = [], []
    for f in frames:
        t, a, rest = f[0], f[1], f[2:]
        z = 1 + a * (FACE_ZOOM - 1)
        scale.append((t, round(z, 4), round(z, 4), *rest))
        move.append(
            (t, round(fx + a * (cx - fx) - z * fx, 2), round(fy + a * (cy - fy) - z * fy, 2), *rest)
        )
    return {"scale": keys2(scale), "translate": keys2(move)}


def anim_celebrate() -> dict:
    """A batch finished: the view zooms in on the face, the bird blinks twice as sun
    sparkles pop and twinkle around its head, opens into happy eyes and a smile,
    then blinks back and the view zooms out to the whole bird."""
    d = 2.4
    blink1, blink2, blink3 = 0.5, 0.8, 1.82  # each shuts over 0.06s and opens over 0.1s
    happy = blink2 + 0.06  # the eye swaps while shut, so it opens happy
    unhappy = blink3 + 0.06
    zoom_out = 1.75
    happy_eye = 1.5

    def blink(t: float, before: float = 1, after: float = 1) -> list[tuple]:
        """Shut from `before` size, open to `after` size."""
        return [(t, before, before, "in"), (t + 0.06, 1, 0.1, "out"), (t + 0.16, after, after)]

    def spark(pop: float, turn: float) -> dict:
        """Pops in on the first blink, twinkles while the face holds, shrinks away
        as the view zooms out."""
        scale: list[tuple] = [(0, 0, 0), (pop, 0, 0, "spring"), (pop + 0.16, 1.2, 1.2)]
        t, big = pop + 0.16, False
        while t + 0.17 < zoom_out:
            t += 0.17
            v = 1.2 if big else 0.82
            scale.append((round(t, 4), v, v))
            big = not big
        scale += [(zoom_out, 1, 1, "in"), (zoom_out + 0.28, 0, 0), (d, 0, 0)]
        return {
            "scale": keys2(scale),
            "rotate": keys1([(0, 0), (pop, 0, "linear"), (zoom_out + 0.28, turn), (d, turn)]),
        }

    return {
        "slots": {
            "eye": {
                "attachment": [
                    {"time": 0, "name": "eye"},
                    {"time": happy, "name": "eye-happy"},
                    {"time": unhappy, "name": "eye"},
                ]
            },
            "pupil": {
                "attachment": [
                    {"time": 0, "name": "pupil"},
                    {"time": happy, "name": None},
                    {"time": unhappy, "name": "pupil"},
                ]
            },
            **show({f"spark{i + 1}": "sparkle" for i in range(len(SPARKS))}),
        },
        "bones": {
            # The camera: in on the face, hold, back out to the whole bird.
            "root": zoom_keys(
                [(0, 0, "out"), (0.45, 1), (zoom_out, 1), (zoom_out + 0.55, 0), (d, 0)]
            ),
            # The happy arc is a thin line, so the eye opens bigger to show it.
            "eye": {
                "scale": keys2(
                    [
                        (0, 1, 1),
                        *blink(blink1),
                        *blink(blink2, after=happy_eye),
                        *blink(blink3, before=happy_eye),
                        (d, 1, 1),
                    ]
                )
            },
            "head": {
                "rotate": keys1(
                    [
                        (0, 0),
                        (0.45, -4),
                        (happy, -4, "out"),
                        (happy + 0.2, -9),
                        (zoom_out, -6),
                        (zoom_out + 0.55, 0),
                        (d, 0),
                    ]
                )
            },
            "jaw": {
                "rotate": keys1(
                    [(0, 0), (happy, 0, "out"), (happy + 0.15, 14), (blink3, 14), (2.0, 0), (d, 0)]
                )
            },
            # A happy puff of the chest as the smile opens.
            "body": {
                "scale": keys2(
                    [
                        (0, 1, 1),
                        (happy, 1, 1, "out"),
                        (happy + 0.14, 1.03, 0.97),
                        (happy + 0.4, 1, 1),
                        (d, 1, 1),
                    ]
                )
            },
            "spark1": spark(blink1, 80),
            "spark2": spark(blink1 + 0.08, -70),
            "spark3": spark(blink1 + 0.12, -90),
            "spark4": spark(blink1 + 0.04, 60),
        },
    }


WEEKEND_STILL = 3.6  # a frame of `weekend` after the sip, eyes happy and beak open (reduced-motion still)


def anim_weekend() -> dict:
    """A beach day, in a Hawaiian shirt under a palm tree. The bird bops to a beat
    (sway, nod, foot tap), eyes its coconut drink, leans down and sips through the
    straw, then straightens up with happy eyes and an open-beak "ahh"."""
    d = 5.0
    sip_body, sip_head, sip_crouch = SIP_POSE
    lean, sip_end, ahh = 2.0, 2.9, 3.3  # reaches the straw, lets go, says ahh
    happy, unhappy = lean + 0.06, 4.46  # the eye swaps while shut

    def taps(beats: list[float]) -> list[tuple]:
        """The front foot taps on each beat."""
        out: list[tuple] = [(0, 0)]
        for b in beats:
            out += [(b - 0.1, 0, "out"), (b, -8), (b + 0.12, 0)]
        return out + [(d, 0)]

    def sway(amp: float, period: float, phase: float) -> dict:
        n = 40
        ts = [d * i / n for i in range(n + 1)]
        wave = [amp * math.sin(2 * math.pi * (t / period + phase)) for t in ts]
        return {"rotate": keys1([(round(t, 4), round(v, 2), "linear") for t, v in zip(ts, wave)])}

    bones: dict = {
        # Bop: sway side to side on the hips, two beats a sway.
        "body": {
            "rotate": keys1(
                [
                    (0, -2),
                    (0.4, 2),
                    (0.8, -2),
                    (1.2, 2),
                    (1.6, 0, "out"),
                    (lean, sip_body),
                    (sip_end, sip_body),
                    (ahh, -5),
                    (4.4, -3),
                    (d, -2),
                ]
            ),
            "translate": keys2(
                [
                    (0, 0, 0),
                    (1.6, 0, 0, "out"),
                    (lean, 0, sip_crouch),
                    (sip_end, 0, sip_crouch),
                    (ahh, 0, 2),
                    (3.7, 0, 0),
                    (d, 0, 0),
                ]
            ),
            # Two gulps through the straw, then a happy puff of the chest.
            "scale": keys2(
                [
                    (0, 1, 1),
                    (lean, 1, 1),
                    (2.2, 0.99, 1.015),
                    (2.4, 1, 1),
                    (2.6, 0.99, 1.015),
                    (2.8, 1, 1),
                    (ahh, 1, 1, "out"),
                    (3.45, 1.04, 0.97),
                    (3.9, 1, 1),
                    (d, 1, 1),
                ]
            ),
        },
        # A nod on every beat, then down to the straw and back with the head tipped up.
        "head": {
            "rotate": keys1(
                [
                    *[(0.4 * i / 2, 7 if i % 2 else 0) for i in range(8)],
                    (1.6, 0, "out"),
                    (lean, sip_head),
                    (sip_end, sip_head),
                    (ahh, -14),
                    (4.4, -10),
                    (d, 0),
                ]
            )
        },
        # Opens on the way down, closes on the straw; opens wide for the "ahh".
        "jaw": {
            "rotate": keys1(
                [
                    (0, 0),
                    (1.6, 0),
                    (1.82, 12),
                    (lean, 0),
                    (3.1, 0, "out"),
                    (3.35, 16),
                    (4.0, 16),
                    (4.3, 0),
                    (d, 0),
                ]
            )
        },
        "eye": {
            "scale": keys2(
                [
                    (0, 1, 1),
                    (0.9, 1, 1, "in"),
                    (0.96, 1, 0.1, "out"),
                    (1.06, 1, 1),
                    (lean, 1, 1, "in"),
                    (happy, 1, 0.1, "out"),
                    (happy + 0.1, 1.5, 1.5),
                    (unhappy - 0.06, 1.5, 1.5, "in"),
                    (unhappy, 1, 0.1, "out"),
                    (unhappy + 0.1, 1, 1),
                    (d, 1, 1),
                ]
            )
        },
        # Eyes the drink just before going for it.
        "pupil": {
            "translate": keys2(
                [
                    (0, 0, 0),
                    (1.25, 0, 0, "out"),
                    (1.4, -2.5, -2.5),
                    (happy, -2.5, -2.5, "stepped"),
                    (happy + 0.01, 0, 0),
                    (d, 0, 0),
                ]
            )
        },
        "leg-front": {"rotate": keys1(taps([0.2, 0.6, 1.0, 1.4, 3.8, 4.2]))},
        "tail": {
            "rotate": keys1(
                [
                    (0, 0),
                    (0.3, 0, "out"),
                    (0.4, 8),
                    (0.55, -2),
                    (0.7, 0),
                    (1.1, 0, "out"),
                    (1.2, 8),
                    (1.35, -2),
                    (1.5, 0),
                    (ahh, 0, "out"),
                    (3.45, 10),
                    (3.65, -3),
                    (3.85, 0),
                    (d, 0),
                ]
            )
        },
        "wing": {"rotate": keys1([(0, 0), (ahh, 0, "out"), (3.45, 5), (3.9, 0), (d, 0)])},
        # The palm sways from its foot, each frond a little out of step in the breeze.
        "palm": sway(1.2, d, 0),
        **{f"frond{i + 1}": sway(4.0, d / 2, 0.17 * i) for i in range(len(FRONDS))},
    }
    return {
        "slots": {
            **show(
                {
                    "shirt": "shirt",
                    "sleeve": "sleeve",
                    "drink": "drink",
                    "palm": "palm",
                    "coconuts": "coconuts",
                    **{f"frond{i + 1}": f"frond{i + 1}" for i in range(len(FRONDS))},
                }
            ),
            "eye": {
                "attachment": [
                    {"time": 0, "name": "eye"},
                    {"time": happy, "name": "eye-happy"},
                    {"time": unhappy, "name": "eye"},
                ]
            },
            "pupil": {
                "attachment": [
                    {"time": 0, "name": "pupil"},
                    {"time": happy, "name": None},
                    {"time": unhappy, "name": "pupil"},
                ]
            },
        },
        "bones": bones,
    }


ANIMATIONS = {
    "idle": anim_idle,
    "working": anim_working,
    "waiting": anim_waiting,
    "error": anim_error,
    "celebrate": anim_celebrate,
    "weekend": anim_weekend,
    "blink": anim_blink,
}


# --------------------------------------------------------------------------- brand images
def brand_images() -> None:
    mark = Image.open(PARTS / "mark.png")
    # Static head mark for the counters and stat tile: trimmed, 4x a 32px display.
    m = mark.crop(mark.getbbox())
    h = 128
    m = m.resize((round(m.width * h / m.height), h), Image.Resampling.LANCZOS)
    m.save(RIG / "magpie-mark.png", optimize=True)
    (RIG / "mark.ts").write_text(
        "// Generated by design/mascot/tools/build_rig.py. Do not edit.\n"
        "/** Width / height of magpie-mark.png. */\n"
        f"export const MARK_RATIO = {m.width} / {m.height}\n"
    )

    # Home-screen icon: full-bleed sun square (iOS rounds the corners itself), the round head
    # sitting low, its chin sinking below the bottom edge.
    def touch_icon(size: int) -> Image.Image:
        ss = 4
        big = size * ss
        art = Image.new("RGBA", (big, big), (*SUN, 255))
        k = big * 0.8 / m.width
        head = m.resize((round(m.width * k), round(m.height * k)), Image.Resampling.LANCZOS)
        art.alpha_composite(
            head, ((big - head.width) // 2 + big // 40, (big - head.height) // 2 + big // 10)
        )
        return art.resize((size, size), Image.Resampling.LANCZOS)

    # Browser favicon: the whole head mark (as in the sidebar badges) on a blue rounded square.
    def favicon(size: int) -> Image.Image:
        ss = 4
        big = size * ss
        art = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(art).rounded_rectangle(
            (0, 0, big - 1, big - 1), radius=big // 5, fill=(*BLUE, 255)
        )
        k = big * 0.72 / m.width
        head = m.resize((round(m.width * k), round(m.height * k)), Image.Resampling.LANCZOS)
        art.alpha_composite(head, ((big - head.width) // 2, (big - head.height) // 2))
        return art.resize((size, size), Image.Resampling.LANCZOS)

    favicon(64).save(PUBLIC / "favicon.png", optimize=True)
    touch_icon(180).save(PUBLIC / "apple-touch-icon.png", optimize=True)


def main() -> None:
    RIG.mkdir(parents=True, exist_ok=True)
    make_shadow()
    make_worm()
    make_dirt()
    make_star()
    make_sky()
    make_palm()
    make_drink()
    names = sorted({a for _, _, _, atts in SLOTS for a in atts})
    page, rects = pack_atlas(names)
    page.save(RIG / "magpie.png", optimize=True)
    atlas = atlas_text(page, rects)
    (RIG / "magpie.atlas").write_text(atlas)

    fx0, fy0 = P(FRAME[0], FRAME[3])
    fx1, fy1 = P(FRAME[2], FRAME[1])
    skin: dict = {}
    for slot, bone, _, atts in SLOTS:
        skin[slot] = {a: attachment(a, bone) for a in atts}
    skeleton = {
        "skeleton": {
            "spine": "4.2.0",
            "x": fx0,
            "y": fy0,
            "width": round(fx1 - fx0, 2),
            "height": round(fy1 - fy0, 2),
            "images": "./images/",
            "audio": "",
        },
        "bones": bone_json(),
        "slots": [
            {"name": s, "bone": b, **({"attachment": a} if a else {})} for s, b, a, _ in SLOTS
        ],
        "skins": [{"name": "default", "attachments": skin}],
        "animations": {name: fn() for name, fn in ANIMATIONS.items()},
    }
    body = json.dumps(skeleton, separators=(",", ":"))
    skeleton["skeleton"]["hash"] = hashlib.sha1((body + atlas).encode()).hexdigest()[:12]
    # Compact: it ships in the app bundle. The Spine Editor reads it as is.
    (RIG / "magpie.json").write_text(json.dumps(skeleton, separators=(",", ":")) + "\n")

    # Spine Editor import bundle: skeleton + loose images + atlas.
    if SPINE_COPY.exists():
        shutil.rmtree(SPINE_COPY)
    (SPINE_COPY / "images").mkdir(parents=True)
    for n in names:
        shutil.copy(PARTS / f"{n}.png", SPINE_COPY / "images" / f"{n}.png")
    shutil.copy(RIG / "magpie.json", SPINE_COPY / "magpie.json")
    shutil.copy(RIG / "magpie.atlas", SPINE_COPY / "magpie.atlas")
    shutil.copy(RIG / "magpie.png", SPINE_COPY / "magpie.png")

    brand_images()
    print(
        f"atlas {page.width}x{page.height}, {len(names)} regions, "
        f"{len(ANIMATIONS)} animations -> {RIG.relative_to(REPO)}"
    )


if __name__ == "__main__":
    main()
