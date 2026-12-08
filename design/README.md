# Design

This folder holds brand and design sources that aren't code. The app's design system (tokens, components and layout rules) lives in [`../DESIGN.md`](../DESIGN.md), and product intent lives in [`../PRODUCT.md`](../PRODUCT.md).

| Path | What |
|---|---|
| [`mascot-brand-guide.md`](mascot-brand-guide.md) | **The magpie:** character, palette, usage levels, sizes, backgrounds, moods and motion, do's and don'ts, and how to rebuild it |
| [`mascot-realistic-brand-guide.md`](mascot-realistic-brand-guide.md) | **The golden-hour magpie:** the whimsical, stylized painted bird for the website and marketing art, its forest world and palette, brand colour over art, formats, and a prompt kit for generating matching art |
| `mascot/realistic/` | The generated reference set (hero, CV, night key, portrait) and approved masters for the golden-hour magpie |
| `mascot/prompts.md` | Every image-model prompt behind the mascot, round by round |
| `mascot/concepts/` | All generated concepts (rounds A–D) and the user's reference image. **D1** was chosen |
| `mascot/source/` | The approved master art and the props sheet the rig is cut from |
| `mascot/parts/` | Rig parts cut by `tools/cut_parts.py`, plus `_check-*` sanity sheets |
| `mascot/spine/` | Spine Editor import bundle (skeleton JSON, atlas, loose images) |
| `mascot/sheets/` | Reference renders used in the brand guide |
| `mascot/tools/` | `cut_parts.py` and `build_rig.py`. Run each with `uv run <script>`, since they declare their own dependencies |
