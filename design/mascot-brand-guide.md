# Pica mascot brand guide: the magpie

This guide covers how the magpie is drawn, where it may appear, how big it may be, what it may stand on and how it moves. It is binding for the app UI, docs, the README and anything else that carries the Pica brand. DESIGN.md defines the wider design system, and this document is the detailed reference for the mascot.

![Character sheet](mascot/sheets/character.png)

## 1. The character

A magpie collects things worth keeping and spots anything shiny. Pica does the same with a career history and with new job finds. The bird is:

- **Minimal.** It is about six flat shapes (head and body, belly, shoulder flash, wing, tail and stick legs) plus one eye. There are no outlines, gradients, textures or feather detail.
- **Bird-like, not chibi.** It has real magpie proportions: a round head, a pointed beak that breaks the head's outline, a long straight tail and thin legs.
- **Friendly.** The eye is white with a black pupil, and the bird looks slightly upward or at the thing it is working on.
- **Facing left.** It always stands facing left, in the same spot on its stage, which points it toward the content and the counter it watches. Moods change what it does and what's around it, never where it stands.

The design came from four rounds of image generation, logged in `mascot/prompts.md`:
1. A kawaii style brief built from transit-card-mascot traits: a chubby body, dot eyes and flat colour.
2. A black body, a protruding beak and white eyes.
3. Black, white and dark blue only, with ruffled feathers and a more bird-like shape.
4. A simplified, geometric version, which became the chosen concept **D1**.

The magpie is an original character. Never prompt for, copy or reference another brand's mascot by name.

### Palette (fixed)

| Role | Hex | Where |
|---|---|---|
| Magpie black | `#16161a` | head, back, chest, beak, legs |
| Magpie white | `#fffdf9` | belly, shoulder flash, eye; dizzy stars, waiting sun and moon, hungry bib and catchlights, shirt hibiscus, celebration rays, party hat trim and dots, blowout stripes and mouthpiece (props) |
| Magpie blue | `#12338e` | wing and tail; hungry fork and bib hem, blue confetti (props) |
| Sun (props only) | `#f6b829` | party hat, blowout tip, sun confetti, hibiscus hearts, the drink's umbrella |
| Coral (props only) | `#ec5c4a` | the weekend shirt; the party hat's pom-pom, the blowout's tube, coral confetti |

The `weekend` beach props add their own fixed tones: a darker coral shirt trim (`#c44036`) with green leaves (`#2e9668`), and warm browns for the coconut. They appear in that scene only. Coral is shared by the `weekend` shirt and the `celebrate` party props, and appears nowhere else.

The art is raster and its colours are fixed. It does **not** follow the theme, so never tint, recolour, invert or filter it. Theme contrast comes from what the bird stands on (section 4).

## 2. Assets

| Asset | File | Kind |
|---|---|---|
| Full bird (rig) | `frontend/src/mascot/rig/magpie.json`, `.atlas` and `.png` | Spine 4.2 cutout rig, animated |
| Head mark | `frontend/src/mascot/rig/magpie-mark.png` | static PNG, round head plus beak |
| Favicon | `frontend/public/favicon.png` (64) and `apple-touch-icon.png` (180) | favicon: whole head on a blue (`--accent`) rounded square; touch icon: head on a full-bleed sun square |
| Source art | `design/mascot/source/magpie-master.png` and `props-sheet.png` | generated originals |
| Spine Editor bundle | `design/mascot/spine/` | skeleton, atlas and loose images |
| Setup wizard scenes | `frontend/src/onboarding/art/{password,cv,details,career}.webp` | still scenes, transparent, 640px; originals in `design/mascot/source/scenes/` |

In code, always use `<Magpie>` (`frontend/src/mascot/Magpie.tsx`) and never the PNGs directly (the setup wizard's still scenes are the one exception, see Level 3):
- `<Magpie mood="idle" size={64} />` gives the full animated bird.
- `<Magpie head size={22} />` gives the static head mark. Its width follows the mark's ratio.
- `<Magpie celebrate onCelebrateEnd={…} />` plays the one-shot celebration where the bird stands: sun rays turn behind it, a party hat drops onto its head, it toots a party blowout as confetti falls, and it ends back in its idle pose.

## 3. Usage levels

There are three levels, and every appearance of the magpie belongs to exactly one of them.

![Usage levels, Sunrise](mascot/sheets/usage-light.png)
![Usage levels, Sunset](mascot/sheets/usage-dark.png)

### Level 1: Mark (the head)

The head means **"something is here for you"**. It is static and never animated by the rig. A short CSS peek-in or hover tilt on the whole image is allowed.

| Use | Size | Background |
|---|---|---|
| Favicon / touch icon | 16, 32, 64, 180 | blue square / full-bleed sun (baked in) |
| Sidebar "finds" counter (new jobs, overdue journal) | 22px tall | sun pill. The head peeks out at the pill's right edge |
| "Jobs to review" stat tile | 30px | sun tile, top-right corner |
| Inline empty state | 20px | 28px `stage` disc |

- Put it only beside a count of **new** things, or in a one-line empty state. It never decorates headings, buttons or menus.
- The minimum height is 16px. Above 32px, use a Level 2 or 3 bird instead of scaling up the mark.

### Level 2: Signature (the full bird, animated)

The bird is the app's **status character**. Its mood always means something.

| Use | Bird | Stage disc |
|---|---|---|
| Worker pill (top bar) | 40px | 42px |
| Worker panel header | 72px | 84px |
| Page empty state | 64px | 84px |
| Weekend work log (dashboard) | 84px, the `weekend` scene | 84px |

- It always stands on a sky stage disc (section 4), 1.05 to 1.3 times its size. The bird is pushed 3 to 10px below the disc's centre so the tail and feet crop naturally.
- Horizontally, the disc's centre is the centre of the head and body, not of all the bird's pixels. The long, thin tail would otherwise pull the bird left. The rig's `FRAME` in `build_rig.py` bakes this in, so never nudge the canvas with CSS.
- The animated bird's minimum size is **40px**. Below that, use the mark.
- Use the page empty state only for genuinely empty collections. Never use it for a missing field or as decoration.

### Level 3: Illustration (large, still or celebrating)

Level 3 covers dialogs and documentation, where the bird is the subject.

| Use | Bird | Stage disc |
|---|---|---|
| Support dialog | 80px | 96px |
| README / docs | 96 to 200px | about 1.15× |
| Setup wizard step scenes (still) | 136px, 264px and 288px | the same size as the scene |

- It is crisp up to **200px** CSS on 2× screens, because the atlas is drawn at half the source resolution. For bigger art, raise `OUT_SCALE` in `cut_parts.py` and rebuild.
- It may celebrate **once** on a real win, such as the first accepted offer. Otherwise it idles.
- **Setup wizard scenes** are still images, not the rig: one per step, the bird with that step's prop (a sun key, a CV sheet, a name badge, a stack of papers). They're shown on the `stage` disc on the wizard's ink brand panel and crossfade between steps. Those props belong to these scenes only. To change one, generate it on chroma green from `source/magpie-master.png` (log the prompt in `mascot/prompts.md`), save it to `source/scenes/` and run `uv run design/mascot/tools/cut_scenes.py`, which keys it and re-fills every pixel with the exact palette.

## 4. Backgrounds

![Allowed and forbidden backgrounds](mascot/sheets/backgrounds.png)

The full bird stands on a **golden-hour sky**: a vertical gradient that's blue down to the bird's feet, with a warm horizon band under them. It's the only gradient in the design system. The worker's state changes the weather, not the bird:

| Token | State | Sky, top to horizon |
|---|---|---|
| `--stage` | idle, working, loading (and every non-worker bird) | `#b3c2ff` → `#d9e0ff` (62%) → `#ffe6c7` (80%) → `#ffd3a8` |
| `--stage-warn` | waiting | `#ffd885` → `#ffe9b8` (62%) → `#ffd6a6` (80%) → `#ffbf8a` |
| `--stage-danger` | error, hungry | `#f6b3c2` → `#ffdbe2` (62%) → `#ffd3c2` (80%) → `#ffb39e` |

All three are `linear-gradient(180deg, …)` values in `index.css`, used as `background: var(--stage)`.

**Rules:**
- **The stage is always light.** Black is half the bird, so every colour in a stage is a light tone the black head and blue wing stand out from. The white belly keeps its black and blue edges, so it still reads at 40px.
- **The stage is the same in both themes.** Like the bird's art, it doesn't follow Sunrise or Sunset. On the ink-violet Sunset UI it reads as a lit window, which is what keeps the bird visible. Never add a dark-theme override.
- **The horizon sits at the feet.** The warm band starts at 62% of the disc's height, just under the bird when it's pushed below centre (section 3). Don't change the stops for one component.
- **The weather follows the worker's mood**, switched by the `mood-waiting`, `mood-error` and `mood-hungry` classes on the worker pill and panel. `error` and `hungry` share the rose sky, so the bird's props tell them apart (section 5). Empty states, the support dialog, the dashboard work log and the setup wizard always use `--stage`.

**The head mark** stands on `--sun` (pills, tile, home-screen icon), on `--accent` in the browser favicon, or on a small `--stage` disc (inline empty state).

**Forbidden:**
- Any dark stage: ink, black, near-black, or a dark tint of a status colour. The black bird disappears on it.
- A stage that changes with the theme.
- The full bird directly on `surface`, `canvas` or any Sunset ground, with no stage.
- `--accent-fill` or any feather-blue fill. It fights the wing and breaks the Two Lights rule.
- A flat pastel disc. It's too close to the belly and the UI, so the bird floats on nothing.
- Any other gradient (diagonal, radial or multi-hue), and photos, patterns, textures or illustrations. Patterns turn into noise at 40px. The one exception is the `celebrate` ray burst (section 5): a rig prop that exists only during that animation, never a stage of its own.
- The full bird on sun. Sun belongs to the head and means "new".
- More than one magpie inside one component.

**Clear space:** keep at least 1/8 of the bird's size free on every side of the stage disc. Nothing may overlap the bird except the worker job count badge on the pill.

The options weighed before the sky was chosen are kept in `mascot/explore/backgrounds/` (`round1.png`, `round2.png`).

## 5. Moods and motion

![Every animation, frame by frame](mascot/sheets/moods.png)

| Animation | App state | Length | What happens | Stage |
|---|---|---|---|---|
| `idle` | queue empty | 4.0s loop | slow breath, a glance up, a tail flick | `stage` |
| `working` | a job is running | 2.2s loop | pulls a worm out of a dirt mound: bends down and bites, yanks back so the worm stretches taut, gives a little, yanks again harder, then dips for a new grip | `stage` |
| `waiting` | jobs are waiting, or the first status isn't in yet | 4.8s loop | time passes: a white sun crosses the sky behind the bird, then a white crescent moon. Each rises behind its back on a gentle arc, passes over its head and sets in front of its beak, fading in and out at the ends. The bird cocks its head up with a springy bob and follows each one with its eye, glancing back as the next rises. It flicks its tail and taps a foot impatiently once a crossing. The sky's colour never changes | `stage-warn` |
| `error` | the worker can't be reached | 3.2s loop | stunned: a white X for an eye and the beak hanging open, it sways on its feet twice a loop with the body and then the drooping head a beat behind, while three white stars circle its crown, bigger as they pass in front | `stage-danger` |
| `hungry` | the LLM credits have run out | 4.4s loop | waiting for a dinner that isn't coming. A white napkin bib with a blue hem is tucked in under its chin and hangs point down over its chest, and it holds a blue fork in its beak. It drums the fork impatiently with three quick nods, the fork whipping down a beat behind each. Its tummy rumbles: the body shakes and squashes, the bib flutters, the tail twitches and it looks down at its belly. Then it looks straight up at you, blinking into big glossy pleading eyes (a pupil that fills the eye, with two white catchlights), and holds the look with a hopeful head tilt, fork raised. It sighs: puffs up, sags with the head and fork drooping, blinks back to its normal eye and starts drumming again | `stage-danger` |
| `celebrate` | queue drained / first accepted offer | 3.0s once | a party, in its usual spot and facing left. A burst of soft white sun rays fades in behind the bird, opening out as it comes, and turns slowly for the whole party. The rays fade toward their tips, so they never show the canvas's edge, and fade out again at the end. A sun party hat with a coral pom-pom drops out of the sky; the bird looks up, the hat lands on its crown with a squash and a wobble, and it blinks into happy eyes. A rolled-up coral party blowout pops into its beak. It puffs up and toots: the blowout unrolls with a flutter while sun, coral and blue confetti falls in front of it. The blowout rolls back up, gives one little toot more, then hat and blowout pop away, it blinks back and ends in its idle pose, so the mood it returns to picks up without a jump | as the mood |
| `weekend` | dashboard work log, collapsed on Saturdays and Sundays | 4.0s loop | a beach day. In its usual spot and facing left, the bird wears a coral Hawaiian shirt with white hibiscus, and a coconut drink with a striped straw and a sun umbrella stands in front of its beak. It just wobbles slowly on its feet, the body and head a beat behind. The props carry the meaning, so the motion stays calm | `stage` |
| `blink` | overlay on idle, working, waiting and weekend | every 4.6s | the eye squashes shut for 0.2s. `hungry` blinks inside its own loop instead, to swap its eyes | |

Rules:
- **Tell `hungry` from `error` by the props, not the sky.** Both stand on `stage-danger`. `error` is a dazed bird: an X eye, stars circling the crown, a slow sway. `hungry` is a bird asking for food: a bib on the chest, a fork in the beak, nods and pleading eyes. Never give `hungry` stars or the X, and never give `error` the bib or fork. Both sets of props sit inside the 40px pill's disc, which crops the ground, so they read at every size.
- **One mood at a time.** A mood change crossfades over 0.25s. Never cut between moods.
- **Celebrate only on a real completion.** It's the only mood with a ray burst, a party hat and confetti, so they always mean "done". The worker celebrates after the queue has stayed empty for 2s following real work. The support dialog celebrates once for an accepted offer. Never loop it, and never trigger it on page load or a click.
- **At most two animated birds on screen.** In practice that is the worker pill plus one page-level bird. All birds share one `requestAnimationFrame` loop, and birds that are scrolled away or in a hidden tab don't tick.
- **Reduced motion** (`prefers-reduced-motion: reduce`):
  - every bird renders one still frame of its mood (for error, the bird leaning back with the stars spread over its crown; for hungry, the pleading look with the fork raised);
  - `celebrate` is skipped and reports done straight away;
  - CSS peeks on the mark collapse to 1ms through the global rule in `index.css`.
- Motion is always character motion: breathing, tugging, looking. The bird never moves around the layout or leaves its stage.
- **No camera moves.** Every animation, `celebrate` included, keeps the bird at the same size and in the same spot on its stage. At the 40px pill the props carry a celebration: the turning rays, the sun hat on the black head, the coral blowout and the falling confetti read where a small hop or a zoom on the face did not.
- **Props come and go inside the animation.** The rays, party hat, blowout and confetti exist only during `celebrate`: the rays fade in and out, the hat falls in from above the canvas, the confetti falls out past its bottom, and the hat and blowout pop away before the end. The stage is bare again when the next mood starts.

## 6. Do's and don'ts

**Do:**
- Use `<Magpie>` for every appearance, at the sizes in section 3.
- Put the full bird on a sky stage disc, and switch the sky's weather with the worker mood.
- Face the bird toward what it watches. By a counter that means facing left, on the counter's right.
- Let the mood carry the meaning, and keep the copy next to it plain.

**Don't:**
- Recolour, tint, outline, add a drop shadow to, stretch, rotate, or crop the head of the bird. Never mirror it.
- Add speech bubbles, accessories, text or props beyond the rig's own (worm and dirt, sun and moon, dizzy stars, the hungry bib and fork, the weekend's shirt and coconut drink, and the celebration's rays, party hat, blowout and confetti). The shirt is worn in `weekend` only, the bib in `hungry` only and the party hat in `celebrate` only.
- Zoom or scale the bird's canvas, with CSS or in the rig.
- Use the head on anything that isn't new or empty, or the full bird on sun.
- Show the old round SVG magpie, the pre-D1 concepts or any other mascot.
- Animate the bird with CSS transforms on its parts. All rig motion lives in the Spine animations.

## 7. How the rig is made, and how to change it

The pipeline is deterministic: the same inputs give the same files.

```
prompts.md ──(image model)──▶ source/magpie-master.png, source/props-sheet.png
             uv run design/mascot/tools/cut_parts.py  ──▶ design/mascot/parts/*.png + parts.json
             uv run design/mascot/tools/build_rig.py  ──▶ frontend/src/mascot/rig/* , public favicons,
                                                         design/mascot/spine/ (Spine Editor bundle)
```

- **`cut_parts.py`** classifies the flat master art by colour and cuts the rig parts:
  - body, head disc, beak (split for the open beak), eye, pupil, wing, tail and both legs;
  - hidden fills under the wing and tail extensions, so moving parts never show holes;
  - the happy-eye arc and the stunned X eye, drawn procedurally (`EYE_HAPPY`, `EYE_X`);
  - the `weekend` Hawaiian shirt, cut from the bird's own body and wing masks so it fits exactly: a `shirt` torso open at the chest in a V, with a hem above the belly's bottom, and a `sleeve` over the wing's shoulder. `NECK`, `SHIRT_V`, `SHIRT_HEM` and `SLEEVE_LEN` shape it, and `SHIRT_FLOWERS` and `SHIRT_LEAVES` place its print;
  - the props, keyed from chroma green.

  It writes `_check-assembled.png` and `_check-exploded.png` for a visual check.
- **`build_rig.py`** is the source of truth for the bones, draw order and every animation. They are plain Python, with easing curves matching the app's `--ease-out` and `--ease-spring`. It packs the atlas and writes the Spine 4.2 JSON.
  - It also draws the `working` props procedurally: the shadow, a worm segment, the dirt mound (and its front lip, drawn in front of the worm so it comes out of the hole) and a clod.
  - It also draws the `celebrate` props (`make_party()`):
    - the ray burst: `RAYS` white wedges, each `RAY_SPREAD` degrees wide and with its own bone, fanned round a `burst` hub at `BURST_AT`, the canvas's centre. They are drawn behind the whole bird at `RAY_ALPHA`, so the sky shows through and the white belly keeps its edge.
      - Every stage disc is larger than its canvas, so a ray that reached the canvas's edge would show a straight cut. Each ray therefore fades out from `RAY_FADE` of its length to nothing at `RAY_LEN`, which is under half the canvas's side. Don't lengthen the rays past that.
      - The hub turns the rays slowly and opens and closes them while they fade in and out;
    - the party hat, a sun cone with a white trim and dots and a coral pom-pom, on a `hat` bone seated on the crown at `HAT_AT` and tilted back by `HAT_TILT`. It falls from `HAT_DROP` above its seat;
    - the party blowout, a white mouthpiece on a `blow` bone held between the beak halves at `MOUTH`, and a coral paper tube of `BLOW_SEGS` chained bones. `BLOW_CURL` bends each joint to roll it into a spiral, and the animation unrolls it base first and rolls it back tip first;
    - the confetti, sun, coral and blue strips listed in `CONFETTI` (where each falls and when). They fall from `CONFETTI_Y[0]` to `CONFETTI_Y[1]` in `CONFETTI_FALL`, swaying, spinning and flipping, and are drawn in front of the bird. The build asserts that the last piece is gone before the animation ends.
  - It also draws the `waiting` sun (a disc with eight rays) and crescent moon, both in magpie white (`SKY_COLOR`) and drawn behind the whole bird. `SKY_RISE`, `SKY_SET` and `SKY_TOP_Y` set their arc, which is sampled at 30fps, and `WAITING_CROSS` sets how long one crossing takes. The arc stays inside the canvas, because the 72px panel canvas is smaller than its 84px disc and would show a straight cut at its edge. The pupil is keyed from the same arc, so the eye follows whichever body is up.
  - It also draws the `error` dizzy star, a soft five-pointed star in magpie white (`DIZZY_COLOR`), so it reads on the warm `stage-danger` sky and stays apart from the sun of the celebration props. `DIZZY_C` and `DIZZY_R` set the orbit around the crown. It sits above and behind the eye, so a star never covers the X. `ERROR_WOBBLE` sets the sway's period.
  - It also draws the `hungry` props (`make_hungry()`): the napkin `bib` on a bone at the throat (`BIB_AT`), outlined by `BIB_TOP` and `BIB_BOTTOM` with a `BIB_HEM`, and drawn in front of the wing; the `fork`, held between the beak halves at `MOUTH` and tilted up by `FORK_TILT`, its handle, head and three bold tines set by `FORK_HANDLE`, `FORK_HEAD` and `FORK_TINE`; and `pupil-plead`, a pupil of `PLEAD_R` centred on the eye with two `PLEAD_LIGHTS`. `HUNGRY_NODS`, `HUNGRY_RUMBLE`, `HUNGRY_PLEAD` and `HUNGRY_SIGH` time the loop. The fork's tip stays inside the 40px pill's disc through the whole loop: check that if you lengthen it or change the head's keys.
  - It also draws the `weekend` coconut `drink` (shell, flesh, a striped straw and a sun umbrella) at `DRINK_AT`, its straw leaning toward the beak up to `STRAW_TOP`.
  - The worm is four overlapping segments. Their keys are computed from the bird's own timelines (forward kinematics on the beak, sampled at 30fps), so the worm never leaves the beak: it bows and wriggles when slack and pulls straight, stretching thinner, when taut. Change the bird's `working` keys and the worm follows on the next build.
- **Preview:** run `npm run dev` in `frontend/` and open `/mascot-preview.html`. The views are:
  - `?view=strips`: frame-by-frame filmstrips (celebrate shows its key beats, not even steps);
  - `?view=live`: every mood looping, with a celebrate button;
  - `?view=usage` and `?view=backgrounds`: what the sheets in this guide were rendered from.

  Add `&theme=dark` for Sunset.
- **Player:** `frontend/src/mascot/spine/` is a small in-house Canvas2D player with no dependencies.
  - It supports bones, region attachments, and rotate/translate/scale/attachment/rgba (alpha) timelines with linear, stepped and bezier curves.
  - It throws on anything else (meshes, IK, shear, rotated atlas regions), so an unsupported rig fails loudly.
  - The official Spine runtimes are not used. Their licence requires a Spine Editor licence and doesn't fit this repo's GPLv3.
- **Spine Editor:** in the Editor, use *Import Data* on `design/mascot/spine/magpie.json`. Images resolve from `./images/`.
  - If you edit the rig in the Editor, export JSON 4.2 plus the atlas, with no rotation, no whitespace stripping and no meshes, into `frontend/src/mascot/rig/`.
  - Then stop running `build_rig.py`, or port your changes back into it, because it overwrites those files.

### Changing the art

1. Generate new art from a prompt in the same style and log the prompt and model in `mascot/prompts.md`.
2. Replace `source/magpie-master.png`.
3. If the art's geometry moved, re-measure the geometry constants at the top of `cut_parts.py`:
   - `HEAD_C` / `HEAD_R`: the head circle;
   - `BEAK_X`: the beak cut;
   - `SEAM`: the wing/tail seam.
4. Rebuild with both scripts.
5. Check the `_check-*` images and the preview, at 40px and at 200px.
6. Re-render the sheets in `design/mascot/sheets/` from the preview views with 2× screenshots.
