# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10", "numpy>=1.26", "scipy>=1.11"]
# ///
"""Cut the magpie's rig parts out of the generated master art.

    uv run design/mascot/tools/cut_parts.py

Inputs (``design/mascot/source/``):
  * ``magpie-master.png``: the approved concept (D1). Flat art in four colours:
    lilac background, black, white and dark blue.
  * ``props-sheet.png``: four props on chroma green.

Outputs (``design/mascot/parts/``):
  * one transparent PNG per part, rendered at ``OUT_SCALE`` of the source;
  * ``parts.json``: each part's top-left corner in *source* pixels, plus its
    size. ``build_rig.py`` places attachments from it.
  * ``_check-assembled.png`` / ``_check-exploded.png``: visual sanity sheets.

How it works: the master is upsampled ``SS`` times and every pixel is
classified to the nearest palette colour. Parts are boolean masks over those
labels. Rig-only geometry (head disc, beak cut, wing/tail seam, hidden fill
under the wing, tail and leg extensions) is computed from the constants
below. Each mask is box-downsampled for anti-aliasing and re-filled with the
pure palette colours, so every part is perfectly flat and seams vanish where
parts overlap.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import ConvexHull

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source" / "magpie-master.png"
PROPS = ROOT / "source" / "props-sheet.png"
OUT = ROOT / "parts"

SS = 2  # analysis supersampling of the 1024px master
OUT_SCALE = 0.5  # parts are written at half the source resolution
DOWN = int(SS / OUT_SCALE)  # box factor from analysis grid to output grid

# Brand palette: the pure fills the parts are re-coloured with.
BLACK = (22, 22, 26)  # #16161a
WHITE = (255, 253, 249)  # #fffdf9
BLUE = (18, 51, 142)  # #12338e
# Colours sampled from the master, used only for classification.
CLASSIFY = np.array([[241, 234, 247], [22, 22, 26], [254, 252, 249], [18, 51, 142]], np.float32)
BG, K, W, B = range(4)

# Rig geometry, in source pixels (y down).
HEAD_C = (372.0, 292.0)  # least-squares fit of the crown arc
HEAD_R = 120.0
HEAD_YMAX = 388.0  # the head piece stops above the chest
BEAK_X = 268.0  # vertical cut between beak and head
BEAK_TUCK = 6.0  # how far each beak half runs on under its neighbour (two output px and more)
SEAM = ((585.0, 616.0), (775.0, 629.0))  # wing above, tail below
TAIL_EXTEND = 90.0  # tail is swept this far back under the body
# The tail's hinge in the rig: where its axis leaves the body, under the wing.
TAIL_ROOT = (600.0, 597.0)
# Under the wing the tail is filled this far above the seam, so a lifted wing shows
# tail rather than sky; but only where the fill stays under the wing in every pose the
# rig puts them in that does not lift the wing, so it never pokes out past the wing.
TAIL_UNDER = 60.0
# (tail, wing) rotations in degrees, Spine style (positive turns the tip up): a tail
# flick under a resting wing, and the dips of `hungry` and `error`.
TAIL_POSES = [(10.0, 0.0), (-10.0, -4.0), (-5.5, -4.0), (-2.5, -4.0)]
LEG_EXTEND = 26.0  # leg tops are swept up under the belly
EYE_HAPPY = {"r": 15.0, "w": 6.0}  # procedural happy-eye arc
EYE_X = {"r": 22.0, "w": 15.0}  # procedural stunned eye: X half-size and stroke

# The `weekend` Hawaiian shirt, cut from the bird's own body and wing so it fits
# exactly: a torso from the neckline down to a hem above the belly's bottom, open at
# the chest in a V, and a short sleeve over the wing's shoulder. Source px.
SHIRT = (236, 92, 74)  # coral
SHIRT_DARK = (196, 64, 54)  # collar, hems
FLOWER = (255, 253, 249)  # magpie white hibiscus
FLOWER_HEART = (246, 184, 41)  # --sun
LEAF = (46, 150, 104)
NECK = ((262.0, 404.0), (600.0, 318.0))  # the neckline, front to back
SHIRT_HEM = 628.0
SHIRT_V = ((276.0, 398.0), (352.0, 398.0), (300.0, 486.0))  # the open collar
WING_AXIS = ((410.0, 372.0), (0.826, 0.562))  # shoulder and the wing's direction
SLEEVE_LEN = 168.0  # how far down the wing the sleeve reaches
# Hibiscus flowers (centre, radius) and leaves (centre, length, angle in degrees).
SHIRT_FLOWERS = [
    (320.0, 455.0, 40.0),
    (392.0, 585.0, 44.0),
    (520.0, 612.0, 36.0),
    (470.0, 420.0, 40.0),
]
SHIRT_LEAVES = [(352.0, 520.0, 66.0, -35.0), (300.0, 600.0, 60.0, 30.0), (560.0, 470.0, 64.0, 20.0)]


def load_labels() -> tuple[np.ndarray, int, int]:
    im = Image.open(SRC).convert("RGB")
    up = im.resize((im.width * SS, im.height * SS), Image.Resampling.BICUBIC)
    a = np.asarray(up, np.float32)
    d = ((a[:, :, None, :] - CLASSIFY[None, None]) ** 2).sum(-1)
    lab = d.argmin(-1).astype(np.uint8)
    # Anti-aliased transition pixels (black->white greys, edge tints) classify
    # as stray background or blue specks. Keep only the real regions and give
    # every other pixel the label of its nearest real region.
    # The background is opened first: a hairline of blue/white transition
    # pixels classifies as background and would otherwise join the outer
    # background where the wing meets the silhouette.
    bg = largest(ndi.binary_opening(lab == BG, iterations=SS))
    valid = bg | largest(lab == B)
    for k in (K, W):
        lab_k, n = ndi.label(lab == k)
        sizes = ndi.sum(np.ones_like(lab_k), lab_k, range(1, n + 1))
        valid |= np.isin(lab_k, 1 + np.flatnonzero(sizes >= 100 * SS * SS))
    iy, ix = ndi.distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return lab[iy, ix], im.width, im.height


def turn(x: np.ndarray, y: np.ndarray, c: tuple[float, float], deg: float) -> tuple[np.ndarray, np.ndarray]:
    """Turn source points (y down) about c by a Spine rotation: positive turns a point
    to the right of c upward."""
    a = math.radians(deg)
    dx, dy = x - c[0], y - c[1]
    return c[0] + dx * math.cos(a) + dy * math.sin(a), c[1] - dx * math.sin(a) + dy * math.cos(a)


def largest(mask: np.ndarray) -> np.ndarray:
    lab, n = ndi.label(mask)
    sizes = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
    return lab == 1 + int(np.argmax(sizes))


def comps(mask: np.ndarray) -> list[tuple[np.ndarray, tuple[float, float], int]]:
    """Connected components as (mask, centroid-in-source-px, area), largest first."""
    lab, n = ndi.label(mask)
    out = []
    for i in range(1, n + 1):
        m = lab == i
        area = int(m.sum())
        if area < 40 * SS * SS:
            continue
        cy, cx = ndi.center_of_mass(m)
        out.append((m, (cx / SS, cy / SS), area))
    return sorted(out, key=lambda c: -c[2])


def near(c: tuple[float, float], x: float, y: float, tol: float = 40) -> bool:
    return abs(c[0] - x) < tol and abs(c[1] - y) < tol


def sweep(mask: np.ndarray, dx: float, dy: float, dist: float) -> np.ndarray:
    """Union of the mask shifted along (dx, dy) for every step up to ``dist`` source px."""
    out = mask.copy()
    n = int(dist * SS)
    norm = (dx * dx + dy * dy) ** 0.5
    ux, uy = dx / norm, dy / norm
    for k in range(1, n + 1):
        out |= ndi.shift(mask, (uy * k, ux * k), order=0, mode="constant", cval=False)
    return out


def render(
    layers: list[tuple[np.ndarray, tuple[int, int, int]]],
    name: str,
    parts: dict,
    down: int = DOWN,
) -> None:
    """Downsample disjoint colour layers into one premultiplied-correct RGBA part.

    ``down`` is the box factor from the analysis grid; the default gives
    ``OUT_SCALE``, ``SS`` gives the source's own resolution.
    """
    DOWN = down  # noqa: N806
    union = np.zeros_like(layers[0][0])
    for m, _ in layers:
        union |= m
    ys, xs = np.where(union)
    pad = 2 * DOWN
    y0 = max(0, (ys.min() - pad) // DOWN * DOWN)
    x0 = max(0, (xs.min() - pad) // DOWN * DOWN)
    y1 = min(union.shape[0], -(-(ys.max() + pad) // DOWN) * DOWN)
    x1 = min(union.shape[1], -(-(xs.max() + pad) // DOWN) * DOWN)
    h, w = (y1 - y0) // DOWN, (x1 - x0) // DOWN
    acc_rgb = np.zeros((h, w, 3), np.float32)
    acc_a = np.zeros((h, w), np.float32)
    taken = np.zeros_like(union)
    for m, col in layers:
        m = m & ~taken  # layers listed first win
        taken |= m
        cov = m[y0:y1, x0:x1].reshape(h, DOWN, w, DOWN).mean((1, 3))
        acc_rgb += cov[..., None] * np.array(col, np.float32)
        acc_a += cov
    rgb = np.where(acc_a[..., None] > 0, acc_rgb / np.maximum(acc_a, 1e-6)[..., None], 0)
    rgba = np.dstack([rgb, np.clip(acc_a, 0, 1) * 255]).round().astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(OUT / f"{name}.png", optimize=True)
    parts[name] = {"x": x0 / SS, "y": y0 / SS, "w": w, "h": h}


def disc(shape: tuple[int, int], cx: float, cy: float, r: float) -> np.ndarray:
    yy, xx = np.mgrid[: shape[0], : shape[1]]
    return (xx / SS - cx) ** 2 + (yy / SS - cy) ** 2 <= r * r


def cut_magpie(parts: dict) -> None:
    lab, w, h = load_labels()
    shape = lab.shape
    yy, xx = np.mgrid[: shape[0], : shape[1]]
    sx, sy = xx / SS, yy / SS

    black = comps(lab == K)
    white = comps(lab == W)
    blue = comps(lab == B)[0][0]

    main = black[0][0]
    pupil = next(m for m, c, _ in black if near(c, 345, 255, 25))
    legs = sorted([(m, c) for m, c, _ in black if c[1] > 650], key=lambda t: t[1][0])
    eye_ring = next(m for m, c, _ in white if near(c, 348, 255, 25))
    shoulder = next(m for m, c, _ in white if near(c, 500, 385, 60))
    belly = next(m for m, c, _ in white if near(c, 450, 560, 80))
    eye = ndi.binary_fill_holes(eye_ring | pupil)

    # Wing vs tail: a straight seam the art already hints at.
    (ax, ay), (bx, by) = SEAM
    seam_y = ay + (sx - ax) * (by - ay) / (bx - ax)
    tail_vis = blue & (sy > seam_y) & (sx > ax)
    wing_blue = blue & ~tail_vis

    beak = main & (sx < BEAK_X)
    head_disc = disc(shape, *HEAD_C, HEAD_R)
    head = (main | eye) & ~beak & head_disc & (sy < HEAD_YMAX)

    # Body: everything black and the belly, with the eye area filled black and
    # the region hidden under the wing filled in so flaps never show a hole.
    body_vis = (main & ~beak) | eye | belly
    covered = wing_blue | shoulder
    region = body_vis | covered
    outline = region & ~ndi.binary_erosion(region)
    hull_pts = np.c_[xx[outline], yy[outline]]
    hull = ConvexHull(hull_pts)
    poly = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(poly).polygon([tuple(hull_pts[i]) for i in hull.vertices], fill=1)
    hull_mask = np.asarray(poly, bool)
    # Only fill under the wing, and never past the body's own back edge.
    hidden = hull_mask & covered & ~body_vis & (sx < 600)
    # Each hidden pixel takes the colour of the nearest visible body pixel, so
    # the black back and the white belly meet halfway under the wing.
    iy, ix = ndi.distance_transform_edt(~body_vis, return_distances=False, return_indices=True)
    hidden_white = hidden & belly[iy, ix]
    hidden_black = hidden & ~hidden_white
    body_black = (main & ~beak) | eye | hidden_black
    body_white = belly | hidden_white

    # Tail: the visible strip continued straight back along its own axis, as
    # wide as its root, so it reads as one feather even when the wing lifts.
    ty, tx = np.where(tail_vis)
    pts = np.c_[tx, ty].astype(np.float64) / SS
    centre = pts.mean(0)
    evals, evecs = np.linalg.eigh(np.cov(pts.T))
    axis = evecs[:, evals.argmax()]
    if axis[0] < 0:  # point down the tail (toward its tip)
        axis = -axis
    normal = np.array([-axis[1], axis[0]])
    u = (pts - centre) @ axis
    v = (pts - centre) @ normal
    root = u < u.min() + 40
    v_lo, v_hi = np.percentile(v[root], [2, 98])
    gu = (sx - centre[0]) * axis[0] + (sy - centre[1]) * axis[1]
    gv = (sx - centre[0]) * normal[0] + (sy - centre[1]) * normal[1]
    strip = (gv >= v_lo) & (gv <= v_hi) & (gu >= u.min() - TAIL_EXTEND) & (gu <= u.min() + 40)
    # Clip to what hides it at rest (body, wing) plus the gap between the body's
    # back edge and the wing that only opens when the wing lifts.
    tail = tail_vis | (strip & (hull_mask | covered))
    under = covered & (sy <= seam_y) & (sy > seam_y - TAIL_UNDER) & (sx > ax)
    for tail_deg, wing_deg in TAIL_POSES:
        # Where each pixel goes on the posed tail, seen from the posed wing's frame.
        px, py = turn(sx, sy, TAIL_ROOT, tail_deg)
        px, py = turn(px, py, WING_AXIS[0], -wing_deg)
        ix = np.clip(np.rint(px * SS), 0, shape[1] - 1).astype(int)
        iy = np.clip(np.rint(py * SS), 0, shape[0] - 1).astype(int)
        under &= covered[iy, ix]
    tail |= under
    parts["_tail"] = {"root": TAIL_ROOT}

    render([(body_white, WHITE), (body_black, BLACK)], "body", parts)
    render([(head, BLACK)], "head", parts)
    render([(tail, BLUE)], "tail", parts)
    render([(shoulder, WHITE), (wing_blue, BLUE)], "wing", parts)
    render([(eye, WHITE)], "eye", parts)
    render([(pupil, BLACK)], "pupil", parts)

    # Beak split along tip -> base-middle so the lower half can open.
    by_, bx_ = np.where(beak)
    tip = (bx_.min() / SS, by_[bx_.argmin()] / SS)
    base_ys = by_[bx_ >= bx_.max() - SS] / SS
    base = (BEAK_X, (base_ys.min() + base_ys.max()) / 2)
    length = float(np.hypot(base[0] - tip[0], base[1] - tip[1]))
    side = ((sx - tip[0]) * (base[1] - tip[1]) - (sy - tip[1]) * (base[0] - tip[0])) / length
    # Two soft edges laid over each other let the background through as a hairline,
    # so every edge inside the closed beak sits on solid black. Both halves run
    # BEAK_TUCK past the cut into the head they are drawn over, and the lower half
    # (drawn first) runs BEAK_TUCK up under the upper one.
    tuck = (sx >= BEAK_X) & (sx < BEAK_X + BEAK_TUCK) & (sy >= base_ys.min()) & (sy <= base_ys.max())
    tucked = beak | (main & tuck)
    render([(tucked & (side >= 0), BLACK)], "beak-upper", parts)
    render([(tucked & (side < BEAK_TUCK), BLACK)], "beak-lower", parts)
    parts["_beak"] = {"tip": tip, "base": base}

    for (m, _), name in zip(legs, ("leg-front", "leg-back"), strict=True):
        ly, lx = np.where(m)
        top = ly.min()
        # Leg axis from the shin only (the upper 60%), pointing up.
        shin = ly < top + 0.6 * (ly.max() - top)
        evals, evecs = np.linalg.eigh(np.cov(np.c_[lx[shin], ly[shin]].T))
        ax_ = evecs[:, evals.argmax()]
        if ax_[1] > 0:
            ax_ = -ax_
        top_band = m & (yy < top + 10 * SS)
        body_near = ndi.binary_dilation(body_white | body_black, iterations=4 * SS)
        ext = sweep(top_band, ax_[0], ax_[1], LEG_EXTEND) & body_near
        render([(m | ext, BLACK)], name, parts)
        tx_ = lx[ly < top + 6 * SS].mean() / SS
        parts[name]["hip"] = (float(tx_), float(top / SS))

    cut_shirt(parts, shape, sx, sy, body_black | body_white, shoulder | wing_blue)

    # Happy eye: a white arc (an upturned U) in the eye's place.
    ex, ey = parts["eye"]["x"], parts["eye"]["y"]
    ecx, ecy = ex + parts["eye"]["w"] / OUT_SCALE / 2, ey + parts["eye"]["h"] / OUT_SCALE / 2
    img = Image.new("L", (shape[1], shape[0]), 0)
    d = ImageDraw.Draw(img)
    r, sw = EYE_HAPPY["r"] * SS, EYE_HAPPY["w"] * SS
    cx, cy = ecx * SS, (ecy + 6) * SS
    d.arc((cx - r, cy - r, cx + r, cy + r), 200, 340, fill=1, width=int(sw))
    for ang in (200, 340):
        rr = r - sw / 2
        px = cx + rr * np.cos(np.radians(ang))
        py = cy + rr * np.sin(np.radians(ang))
        d.ellipse((px - sw / 2, py - sw / 2, px + sw / 2, py + sw / 2), fill=1)
    render([(np.asarray(img, bool), WHITE)], "eye-happy", parts)

    # Stunned eye: a bold white X with round ends, a little wider than the eye, so
    # it still reads as an X at the 40px worker pill.
    img = Image.new("L", (shape[1], shape[0]), 0)
    d = ImageDraw.Draw(img)
    r, sw = EYE_X["r"] * SS, EYE_X["w"] * SS
    cx, cy = ecx * SS, ecy * SS
    hw = sw / 2
    for side in (-1, 1):
        d.line((cx - side * r, cy - r, cx + side * r, cy + r), fill=1, width=int(sw))
        for py in (-r, r):
            px = side * py
            d.ellipse((cx + px - hw, cy + py - hw, cx + px + hw, cy + py + hw), fill=1)
    render([(np.asarray(img, bool), WHITE)], "eye-x", parts)

    # Head mark: the round head disc plus the beak, for the brand mark and favicon.
    above = head_disc | beak
    render(
        [
            (eye & ~pupil & above, WHITE),
            (pupil & above, BLACK),
            # Shoulder and wing are filled black: at 16-32px they only read as noise.
            ((main | head | shoulder | wing_blue) & above, BLACK),
        ],
        "mark",
        parts,
        down=SS,
    )
    parts["mark"]["scale"] = 1.0
    parts["_meta"] = {
        "source": SRC.name,
        "source_size": [w, h],
        "out_scale": OUT_SCALE,
        "head_center": HEAD_C,
        "head_radius": HEAD_R,
        "eye_center": (ecx, ecy),
    }


def cut_shirt(
    parts: dict,
    shape: tuple[int, int],
    sx: np.ndarray,
    sy: np.ndarray,
    body: np.ndarray,
    wing: np.ndarray,
) -> None:
    """The `weekend` Hawaiian shirt: coral with white hibiscus and green leaves, a torso
    part over the body and a sleeve part over the wing. Big motifs, so it reads at 84px."""
    (nx0, ny0), (nx1, ny1) = NECK
    below_neck = sy > ny0 + (sx - nx0) * (ny1 - ny0) / (nx1 - nx0)
    img = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(img).polygon([(x * SS, y * SS) for x, y in SHIRT_V], fill=1)
    v_neck = np.asarray(img, bool)
    torso = body & below_neck & (sy < SHIRT_HEM) & ~v_neck
    # The collar: a band along the V and the neckline. The hem: a band along the bottom.
    collar = torso & ndi.binary_dilation(v_neck | ~below_neck, iterations=10 * SS)
    hem = torso & (sy > SHIRT_HEM - 10)

    (ax, ay), (ux, uy) = WING_AXIS
    along = (sx - ax) * ux + (sy - ay) * uy
    sleeve = wing & (along < SLEEVE_LEN)
    cuff = sleeve & (along > SLEEVE_LEN - 14)

    img = Image.new("L", (shape[1], shape[0]), 0)
    heart = Image.new("L", (shape[1], shape[0]), 0)
    leaf = Image.new("L", (shape[1], shape[0]), 0)
    d, dh, dl = ImageDraw.Draw(img), ImageDraw.Draw(heart), ImageDraw.Draw(leaf)
    for cx, cy, r in SHIRT_FLOWERS:
        # Five round petals around a sun heart.
        for i in range(5):
            a = np.radians(-90 + 72 * i + cx)  # each flower turned a little differently
            px, py = cx + 0.52 * r * np.cos(a), cy + 0.52 * r * np.sin(a)
            pr = 0.5 * r
            d.ellipse(((px - pr) * SS, (py - pr) * SS, (px + pr) * SS, (py + pr) * SS), fill=1)
        hr = 0.24 * r
        dh.ellipse(((cx - hr) * SS, (cy - hr) * SS, (cx + hr) * SS, (cy + hr) * SS), fill=1)
    for cx, cy, length, ang in SHIRT_LEAVES:
        # A pointed leaf: two arcs meeting at the tips.
        a = np.radians(ang)
        ca, sa = np.cos(a), np.sin(a)
        pts = []
        for i in range(25):
            u = i / 24
            w = 0.22 * length * np.sin(np.pi * u)
            for_side = (u - 0.5) * length
            pts.append((for_side, w))
        pts += [(x, -w) for x, w in reversed(pts)]
        dl.polygon([((cx + x * ca - y * sa) * SS, (cy + x * sa + y * ca) * SS) for x, y in pts], fill=1)
    flower, heart, leaf = (np.asarray(m, bool) for m in (img, heart, leaf))

    for name, m, trim in (("shirt", torso, collar | hem), ("sleeve", sleeve, cuff)):
        render(
            [
                (trim & m, SHIRT_DARK),
                (heart & m, FLOWER_HEART),
                (flower & m, FLOWER),
                (leaf & m, LEAF),
                (m, SHIRT),
            ],
            name,
            parts,
        )


def key_green(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Key a chroma-green sheet: the de-spilled foreground colour and its alpha."""
    a = np.asarray(Image.open(path).convert("RGB"), np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    alpha = np.clip(1 - (g - np.maximum(r, b)) / 255.0, 0, 1)
    alpha[alpha < 0.04] = 0
    green = np.array([0, 255, 0], np.float32)
    fg = (a - (1 - alpha[..., None]) * green) / np.maximum(alpha[..., None], 1e-3)
    return np.clip(fg, 0, 255), alpha


def save_prop(fg: np.ndarray, alpha: np.ndarray, m: np.ndarray, name: str, target: float, parts: dict) -> None:
    """Crop one keyed prop to its mask and scale its longest side to ``target`` source pixels."""
    m = ndi.binary_dilation(m, iterations=4)
    ys, xs = np.where(m)
    crop = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    rgba = np.dstack([fg[crop], alpha[crop] * 255 * m[crop]]).astype(np.uint8)
    im = Image.fromarray(rgba, "RGBA")
    # Premultiply before resizing so edges keep their colour.
    pm = np.asarray(im, np.float32)
    pm[..., :3] *= pm[..., 3:4] / 255
    k = target * OUT_SCALE / max(im.size)
    size = (max(1, round(im.width * k)), max(1, round(im.height * k)))
    small = np.asarray(
        Image.fromarray(pm.round().astype(np.uint8), "RGBA").resize(size, Image.Resampling.LANCZOS),
        np.float32,
    )
    al = small[..., 3:4]
    small[..., :3] = np.where(al > 0, small[..., :3] * 255 / np.maximum(al, 1), 0)
    Image.fromarray(np.clip(small, 0, 255).round().astype(np.uint8), "RGBA").save(
        OUT / f"{name}.png", optimize=True
    )
    parts[name] = {"x": 0.0, "y": 0.0, "w": size[0], "h": size[1], "prop": True}


def cut_props(parts: dict) -> None:
    """Key the chroma-green props sheet and size each prop to the bird."""
    fg, alpha = key_green(PROPS)
    found = comps(alpha > 0.5)
    # Target sizes are the longest side, in source pixels of the master.
    targets = {"paper": 175, "envelope": 150, "drop": 72, "sparkle": 84}
    quad = {(0, 0): "paper", (1, 0): "envelope", (0, 1): "drop", (1, 1): "sparkle"}
    for m, c, _ in found[:4]:
        name = quad[(int(c[0] * SS > alpha.shape[1] / 2), int(c[1] * SS > alpha.shape[0] / 2))]
        save_prop(fg, alpha, m, name, targets[name], parts)


def check_sheets(parts: dict) -> None:
    """Reassemble the parts in setup pose and lay them out exploded."""
    meta = parts["_meta"]
    sw, sh = meta["source_size"]
    canvas = Image.new("RGBA", (int(sw * OUT_SCALE), int(sh * OUT_SCALE)), (241, 234, 247, 255))
    order = ["tail", "leg-back", "leg-front", "body", "head", "eye", "pupil"]
    order += ["beak-upper", "beak-lower", "wing"]
    for n in order:
        p = parts[n]
        im = Image.open(OUT / f"{n}.png")
        canvas.alpha_composite(im, (round(p["x"] * OUT_SCALE), round(p["y"] * OUT_SCALE)))
    canvas.save(OUT / "_check-assembled.png")

    names = [n for n in parts if not n.startswith("_")]
    cell = 200
    sheet = Image.new("RGBA", (cell * 6, cell * (len(names) // 6 + 1)), (200, 200, 200, 255))
    d = ImageDraw.Draw(sheet)
    for i, n in enumerate(names):
        im = Image.open(OUT / f"{n}.png")
        im.thumbnail((cell - 20, cell - 30))
        ox, oy = (i % 6) * cell, (i // 6) * cell
        sheet.alpha_composite(im, (ox + 10, oy + 20))
        d.text((ox + 6, oy + 4), n, fill=(0, 0, 0, 255))
    sheet.save(OUT / "_check-exploded.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.png"):
        f.unlink()
    parts: dict = {}
    cut_magpie(parts)
    cut_props(parts)
    (OUT / "parts.json").write_text(json.dumps(parts, indent=2, default=float) + "\n")
    check_sheets(parts)
    print(f"wrote {len([n for n in parts if not n.startswith('_')])} parts to {OUT}")


if __name__ == "__main__":
    main()
