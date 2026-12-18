# Design

This folder holds brand and design sources that aren't code. The app's design system (tokens, components and layout rules) lives in [`../DESIGN.md`](../DESIGN.md), and product intent lives in [`../PRODUCT.md`](../PRODUCT.md).

| Path | What |
|---|---|
| [`mascot-brand-guide.md`](mascot-brand-guide.md) | **The magpie:** character, palette, usage levels, sizes, backgrounds, moods and motion, do's and don'ts, and how to rebuild it |
| `mascot/prompts.md` | Every image-model prompt behind the mascot, round by round |
| `mascot/concepts/` | All generated concepts (rounds A–D) and the user's reference image. **D1** was chosen |
| `mascot/source/` | The approved master art and the props sheet the rig is cut from |
| `mascot/parts/` | Rig parts cut by `tools/cut_parts.py`, plus `_check-*` sanity sheets |
| `mascot/spine/` | Spine Editor import bundle (skeleton JSON, atlas, loose images) |
| `mascot/sheets/` | Reference renders used in the brand guide |
| `mascot/tools/` | `cut_parts.py` and `build_rig.py`. Run each with `uv run <script>`, since they declare their own dependencies |
| `onboarding/source/light/` | The sign-in and setup wizard's parallax layers repainted on a bright morning (Nano Banana 3), for the light theme. Prompts in `onboarding/prompts.md` |
| `onboarding/tools/` | `build_light.py`: keys the light layers, puts every step's objects on one shared ground and writes the WebPs the wizard shows |
