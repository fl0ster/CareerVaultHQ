# Pica mascot brand guide: the magpie

This guide covers how the magpie is drawn, where it may appear, how big it may be, what it may stand on and how it moves. It is binding for the app UI, docs, the README and anything else that carries the Pica brand. DESIGN.md defines the wider design system, and this document is the detailed reference for the mascot.

> The magpie, its art and this guide are © Filip Loster, all rights reserved, and not under the code’s AGPL. See [`BRAND.md`](../BRAND.md) for what you may do with them.

![Character sheet](mascot/sheets/character.png)

## 1. The character

A magpie collects things worth keeping and spots anything shiny. Pica does the same with a career history and with new job finds. The bird is:

- **Minimal.** It is about six flat shapes (head and body, belly, shoulder flash, wing, tail and stick legs) plus one eye. There are no outlines, gradients, textures or feather detail.
- **Bird-like, not chibi.** It has real magpie proportions: a round head, a pointed beak that breaks the head's outline, a long straight tail and thin legs.
- **Friendly.** The eye is white with a black pupil, and the bird looks slightly upward or at the thing it is working on.
- **Facing left.** It always stands facing left (the one exception is the bust in Pica speaks, section 3, which faces right, toward its words), in the same spot on its stage, which points it toward the content and the counter it watches. Moods change what it does and what's around it, never where it stands.

The design came from four rounds of image generation, logged in `mascot/prompts.md`:
1. A kawaii style brief built from transit-card-mascot traits: a chubby body, dot eyes and flat colour.
2. A black body, a protruding beak and white eyes.
3. Black, white and dark blue only, with ruffled feathers and a more bird-like shape.
4. A simplified, geometric version, which became the chosen concept **D1**.

The magpie is an original character. Never prompt for, copy or reference another brand's mascot by name.

### Palette (fixed)

| Role | Hex | Where |
|---|---|---|
| Magpie black | `#16161a` | head, back, chest, beak, legs; the hungry tummy rumble marks (props) |
| Magpie white | `#fffdf9` | belly, shoulder flash, eye; dizzy stars, waiting sun and moon, shirt hibiscus, celebration rays, party hat trim and dots, blowout stripes and mouthpiece (props) |
| Magpie blue | `#12338e` | wing and tail; blue confetti (props) |
| Sun (props only) | `#f6b829` | party hat, blowout tip, sun confetti, hibiscus hearts, the drink's umbrella, the tip mark's bulb and glow rays |
| Coral (props only) | `#ec5c4a` | the weekend shirt; the party hat's pom-pom, the blowout's tube, coral confetti |

The `weekend` beach props add their own fixed tones: a darker coral shirt trim (`#c44036`) with green leaves (`#2e9668`), and warm browns for the coconut. They appear in that scene only. Coral is shared by the `weekend` shirt and the `celebrate` party props, and appears nowhere else.

The art is raster and its colours are fixed. It does **not** follow the theme, so never tint, recolour, invert or filter it. Theme contrast comes from what the bird stands on (section 4).

## 2. Assets

| Asset | File | Kind |
|---|---|---|
| Full bird (rig) | `frontend/src/mascot/rig/magpie.json`, `.atlas` and `.png` | Spine 4.2 cutout rig, animated |
| Head mark | `frontend/src/mascot/rig/magpie-mark.png` | static PNG, round head plus beak |
| Tip mark | `frontend/src/mascot/MagpieTip.tsx` | static SVG: the head mark on a round stage, with a flat sun lightbulb centred over it that rises above the stage |
| Favicon | `frontend/public/favicon.png` (64) and `apple-touch-icon.png` (180) | favicon: whole head on a blue (`--accent`) rounded square; touch icon: full-bleed sun square, the head sitting low and right with the rest of the bird (breast, shoulder, wing) cropped by the bottom and right edges |
| Source art | `design/mascot/source/magpie-master.png` and `props-sheet.png` | generated originals |
| Spine Editor bundle | `design/mascot/spine/` | skeleton, atlas and loose images |
| Setup wizard scenes | `frontend/src/onboarding/art/{password,cv,details,career}.webp` | still scenes, transparent, 640px; originals in `design/mascot/source/scenes/` |

In code, always use `<Magpie>` (`frontend/src/mascot/Magpie.tsx`) and never the PNGs directly (the setup wizard's still scenes are the one exception, see Level 3):
- `<Magpie mood="idle" size={64} />` gives the full animated bird.
- `<Magpie mood="weekend" still />` draws one still frame of a mood and never ticks.
- `<Magpie mood="hungry" />` gives the out-of-credits bird. Put it on a `--stage-danger` disc (section 4).
- `<EmptyState>` gives the page empty state: the animated `weekend` bird on its disc, centred, with the line centred underneath it and no card around them; `variant="inline"` gives the one-line version (the still `weekend` bust) and `variant="tip"` the one-line version with the tip mark.
- `<ErrorState errors={…} onRetry={…}>` gives the error state for anything that failed to load: the `error` bird on a `--stage-danger` disc. `variant="page"` (the default) for a page or detail with nothing to show, `variant="inline"` for one part of a page or a dialog, `variant="screen"` when the whole app can't load. Pass every load error of the area at once: they are listed together under one bird. With `onRetry`, a roomy "Try again" button sits under the messages, to the right of the bird.
- Loading states don't use the bird: a page or detail opened for the first time (nothing cached yet) shows `<LoadingState>` from `src/shell/`, shimmering skeleton blocks like the dashboard's skeleton tiles (screen readers hear "Loading"). It fades in after 250ms, so a quick load never flashes it. While it shows, the page's search box and filters stay hidden. Refetches of data already on screen don't use it.
- `<Magpie head size={22} />` gives the static head mark. Its width follows the mark's ratio.
- `<MagpieTip />` gives the tip mark: a 28px-wide scene whose bottom square fills a 28px stage disc and whose bulb rises 8px above it. In practice, use it through `<EmptyState variant="tip">` or `<MagpieSays compact tip>`.
- `<MagpieSays>…</MagpieSays>` gives Pica speaks: a still bust, facing right, beside a speech bubble holding AI-written advice. `compact` is the one-line size, `tip` swaps the bust for the tip mark, mirrored to face its words (only the interview prep board's "Watch out for"), and `bare` drops the bubble inside an ink popup, which already is one.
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
| Inline tip (empty state that explains) | 28px tip mark on the disc, its bulb rising 8px above it | 28px `stage` disc |

The plain one-line empty state isn't a mark any more: it shows the `weekend` bird, cropped (Level 2).

- Put it only beside a count of **new** things, or (as the tip mark) in a one-line empty state that explains or the prep board's "Watch out for" remark. It never decorates headings, buttons or menus.
- **The tip mark** means **"good to know"**: a one-line empty state whose copy tells the user something, such as when it fills in or what to do next ("The flow appears once you have applied somewhere."). A plain "nothing here" line uses the inline weekend bust (Level 2).
  - A flat sun (`--sun`) bulb sits straight above the head's crown, with four short sun glow rays, a small white highlight and a magpie-black screw base. No outlines, gradients or "i", like the bird itself.
  - The head is 18px tall on the 28px disc, with its crown just above the middle, so the eye and beak read at a glance. The disc's round edge crops its chin. The head leans 2px right of the disc's centre so the whole beak stays on the stage.
  - The bulb is the one part of any mark allowed past its stage: it sits centred on the disc, horizontally and on its top edge, so its top half and its glow rays rise about 8px above the circle, and its screw base rests just over the crown. The bulb doesn't follow the head's lean. Breaking the circle gives the bulb room and keeps the icon from feeling cramped. Leave those 8px clear above the disc: the `tip` line carries a larger top margin for it.
  - This crop and overhang are drawn into the mark (the head is clipped to the disc inside the SVG, and the stage itself doesn't clip). Don't crop, clip or nudge it further with CSS.
  - It only ever appears on the 28px `stage` disc. Never on sun, which means "new".
- The minimum height is 16px. Above 32px, use a Level 2 or 3 bird instead of scaling up the mark.

### Level 2: Signature (the full bird, animated)

The bird is the app's **status character**. Its mood always means something.

| Use | Bird | Stage disc |
|---|---|---|
| Worker pill (top bar) | 40px | 42px |
| Worker panel header | 72px | 84px |
| Page empty state | 64px, the `weekend` scene | 84px |
| Inline empty state (one line) | 48px **still** `weekend` frame, cropped to head and shirt | 28px |
| Page error state | 64px, the `error` mood | 84px `stage-danger` |
| Inline error state (one line) | 36px **still** `error` frame, cropped to head, beak and stars | 28px `stage-danger` |
| Pica speaks (AI-written advice) | 64px **still** `idle` frame, facing right, cropped to head, chest and shoulder | 40px, left of its bubble |
| Pica speaks, compact or in an ink popup | 45px, the same crop | 28px |
| Weekend work log (dashboard) | 84px, the `weekend` scene | 84px |
| Jobs to review (dashboard) | 150px **still** `idle` frame, its feet cropped by the box's bottom edge | none: the sun area itself (see below) |

- It always stands on a sky stage disc (section 4), 1.05 to 1.3 times its size, except the finds bird below. The bird is pushed 3 to 10px below the disc's centre so the tail and feet crop naturally.
- Horizontally, the disc's centre is the centre of the head and body, not of all the bird's pixels. The long, thin tail would otherwise pull the bird left. The rig's `FRAME` in `build_rig.py` bakes this in, so never nudge the canvas with CSS.
- The animated bird's minimum size is **40px**. Below that, use the mark.
- **The inline weekend bust** is a cropped bird: `<Magpie mood="weekend" still size={48} />` in the 28px disc, offset so the head, beak and the top of the shirt fill it and the sky shows above the crown. It's a still frame (the `still` prop: one frame, never ticking), so several can share a screen and they don't count toward the two animated birds. The crop lives in `.empty-state.inline` in `mascot.css`. The other two crops are the Pica speaks bust (below) and the inline error bust: a still 36px `error` frame in the 28px rose disc, showing the head, open beak, crossed-out eye and stars (`.error-state.inline`). Apart from the finds bird's feet, don't crop the bird anywhere else.
- **Pica speaks** (`MagpieSays`) is how AI-written advice is shown. It replaces the usual sparkle icon: never mark AI content with sparkles.
  - The bust faces **right**, toward its words, and its bubble's tail points back at the beak. This is the only place the bird is mirrored and the only speech bubble, so both always mean "Pica says". The mirror and the crop live in `.magpie-says` in `mascot.css`; don't repeat them elsewhere.
  - Show the bird down to its chest and wing, never the head mark: a bare head on a disc looks severed. The disc has no border. Only the black chest and blue wing reach its edge; the white shoulder stays inside, because white at the edge melts into a white card and leaves a nick in the circle.
  - It says only text addressed to the user: the offer recommendation, why a job scored as it did, what an interview round will centre on and the one trap to watch out for in it. The suggested answers on the prep board are in the user's own voice, so they stay out of the bubble. Text in the user's own voice, such as a role description for the CV, stays plain, and the bird may add a compact remark on where it came from.
  - Errors, retries and "this is outdated" notes are never in the bubble.
  - The bubble is `accent-bg` with an `accent-border` hairline, or plain `surface` inside a `surface-2` or tinted box. The bird is a still frame, so several may share a screen, one per component, and they don't count toward the two animated birds.
- **The finds bird** is the one full bird that stands on sun, and without a disc: on the bottom edge of the dashboard's "Jobs to review" area, which crops its feet, as the interviewer stands on the prep board's header. It faces left and looks at the count. It is a still frame (it doesn't count toward the two animated birds), it rises into place once on load and stretches up 8px on hover, both as a move of the whole image. It is there only while jobs wait. The crop lives in `.finds-bird` in `dashboard.css`; don't repeat it elsewhere.
- Use the page empty state only for genuinely empty collections. Never use it for a missing field or as decoration.
- **Errors get one bird.** When something fails to load, the stunned `error` bird stands in for it, on a rose `stage-danger` disc. However many loads failed in an area, they share one `<ErrorState>`, listed under one bird, and an empty state never shows beside it. A retry is a roomy "Try again" button under the messages, beside the bird. The bird itself is never a control: no click, no hover ring. Only failed loads get the bird; a failed save or click stays a plain line of `danger-fg` text by the control.
- **Empty states take the day off.** Every empty state shows the `weekend` bird: nothing to do here, so the bird is at the beach. A page empty state shows the whole animated scene; a one-line empty state shows the still bust. The one exception is the tip mark (Level 1), for one-line empty states whose copy explains something.

### Level 3: Illustration (large, still or celebrating)

Level 3 covers dialogs and documentation, where the bird is the subject.

| Use | Bird | Stage disc |
|---|---|---|
| Support dialog | 80px | 96px |
| README / docs | 96 to 200px | about 1.15× |
| Setup wizard finish (celebrates once) | 160px | 184px |
| Whole-app error (server unreachable, a crash) | 120px, the `error` mood | 140px `stage-danger` |

- It is crisp up to **200px** CSS on 2× screens, because the atlas is drawn at half the source resolution. For bigger art, raise `OUT_SCALE` in `cut_parts.py` and rebuild.
- It may celebrate **once** on a real win, such as the first accepted offer. Otherwise it idles.
- **The setup wizard** shows a three-layer parallax illustration on its art panel (`frontend/src/onboarding/art/parallax`: sky, the step's scene, foreground foliage), not the rig. When setup is saved, its finish screen shows the rig on a 184px disc and celebrates once: finishing setup is a real win.

## 4. Backgrounds

![Allowed and forbidden backgrounds](mascot/sheets/backgrounds.png)

The full bird stands on a **golden-hour sky**: a vertical gradient that's blue down to the bird's feet, with a warm horizon band under them. It's one of only two gradients in the design system; the other is the profile card's photo glow (DESIGN.md, Profile Card). The worker's state changes the weather, not the bird:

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
- **The weather follows the worker's mood**, switched by the `mood-waiting`, `mood-error` and `mood-hungry` classes on the worker pill and panel. Empty states, the support dialog, the dashboard work log and the setup wizard always use `--stage`; error states always use `--stage-danger`.
- **A `hungry` bird always stands on `--stage-danger`**, wherever it appears: running out of LLM credits is an error the user has to act on, so it gets the error's rose dusk.

**The head mark** stands on `--sun` (pills, home-screen icon), or on `--accent` in the browser favicon. **The tip mark** stands only on the small 28px `--stage` disc, as does the inline weekend bust. Its bulb rises above the disc into the surrounding background, which is fine: the bulb is sun and reads on every ground. **The Pica speaks bust** stands on a `--stage` disc too, 40px or 28px.

**Forbidden:**
- Any dark stage: ink, black, near-black, or a dark tint of a status colour. The black bird disappears on it.
- A stage that changes with the theme.
- The full bird directly on `surface`, `canvas` or any Sunset ground, with no stage. The sun is light in both themes, so the finds bird reads on it.
- `--accent-fill` or any feather-blue fill. It fights the wing and breaks the Two Lights rule.
- A flat pastel disc. It's too close to the belly and the UI, so the bird floats on nothing.
- Any other gradient (diagonal, radial or multi-hue), and photos, patterns, textures or illustrations. Patterns turn into noise at 40px. The one exception is the `celebrate` ray burst (section 5): a rig prop that exists only during that animation, never a stage of its own.
- The full bird on sun, apart from the finds bird on the dashboard (section 3). Sun means "new", and there it counts new finds.
- More than one magpie inside one component.

**Clear space:** keep at least 1/8 of the bird's size free on every side of the stage disc. Nothing may overlap the bird except the worker job count badge on the pill. The tip mark's bulb, which rises 8px over its disc's top edge, counts as part of the mark: keep the clear space around it too.

The options weighed before the sky was chosen are kept in `mascot/explore/backgrounds/` (`round1.png`, `round2.png`).

## 5. Moods and motion

![Every animation, frame by frame](mascot/sheets/moods.png)

| Animation | App state | Length | What happens | Stage |
|---|---|---|---|---|
| `idle` | queue empty | 4.0s loop | slow breath, a glance up, a tail flick | `stage` |
| `working` | a job is running | 2.2s loop | pulls a worm out of a dirt mound: bends down and bites, yanks back so the worm stretches taut, gives a little, yanks again harder, then dips for a new grip | `stage` |
| `waiting` | jobs are waiting, or the first status isn't in yet | 4.8s loop | time passes: a white sun crosses the sky behind the bird, then a white crescent moon. Each rises behind its back on a gentle arc, passes over its head and sets in front of its beak, fading in and out at the ends. The bird cocks its head up with a springy bob and follows each one with its eye, glancing back as the next rises. It flicks its tail and taps a foot impatiently once a crossing. The sky's colour never changes | `stage-warn` |
| `error` | the worker can't be reached; error states (something failed to load) | 3.2s loop | stunned: a white X for an eye and the beak hanging open, it sways on its feet twice a loop with the body and then the drooping head a beat behind, while three white stars circle its crown, bigger as they pass in front | `stage-danger` |
| `celebrate` | queue drained / first accepted offer | 3.0s once | a party, in its usual spot and facing left. A burst of soft white sun rays fades in behind the bird, opening out as it comes, and turns slowly for the whole party. The rays fade toward their tips, so they never show the canvas's edge, and fade out again at the end. A sun party hat with a coral pom-pom drops out of the sky; the bird looks up, the hat lands on its crown with a squash and a wobble, and it blinks into happy eyes. A rolled-up coral party blowout pops into its beak. It puffs up and toots: the blowout unrolls with a flutter while sun, coral and blue confetti falls in front of it. The blowout rolls back up, gives one little toot more, then hat and blowout pop away, it blinks back and ends in its idle pose, so the mood it returns to picks up without a jump | as the mood |
| `weekend` | dashboard work log, collapsed on Saturdays and Sundays; every empty state (page: animated, one line: a still bust) | 4.0s loop | a beach day. In its usual spot and facing left, the bird wears a coral Hawaiian shirt with white hibiscus, and a coconut drink with a striped straw and a sun umbrella stands in front of its beak. It just wobbles slowly on its feet, the body and head a beat behind. The props carry the meaning, so the motion stays calm | `stage` |
| `hungry` | the worker pill, once this month's LLM allowance (Settings → Cost) is used up | 3.6s loop | out of food. In its usual spot and facing left, the bird tips forward and pecks the bare ground in front of its beak three times, quick and hopeful: the beak opens on the way down and snaps shut on nothing. It straightens up, looks up with its beak hanging wide open like a begging chick, and its tummy rumbles: the bird shivers and two black rumble marks pop out round the front of its belly, jitter and pop away. Then it sighs down at the ground and bends to peck again. The pecking and the rumbling tummy carry the meaning, with no props, so it reads at 40px | `stage-danger` |
| `blink` | overlay on idle, working, waiting, weekend and hungry | every 4.6s | the eye squashes shut for 0.2s | |

Rules:
- **One mood at a time.** A mood change crossfades over 0.25s. Never cut between moods.
- **Celebrate only on a real completion.** It's the only mood with a ray burst, a party hat and confetti, so they always mean "done". The worker celebrates after the queue has stayed empty for 2s following real work. The support dialog celebrates once for an accepted offer. Never loop it, and never trigger it on page load or a click.
- **At most two animated birds on screen.** In practice that is the worker pill plus one page-level bird. All birds share one `requestAnimationFrame` loop, and birds that are scrolled away or in a hidden tab don't tick.
- **Reduced motion** (`prefers-reduced-motion: reduce`):
  - every bird renders one still frame of its mood (for error, the bird leaning back with the stars spread over its crown; for hungry, the bird looking up, beak open and tummy rumbling);
  - `celebrate` is skipped and reports done straight away;
  - CSS peeks on the mark collapse to 1ms through the global rule in `index.css`.
- Motion is always character motion: breathing, tugging, looking. The bird never moves around the layout or leaves its stage (the finds bird's rise and stretch, section 3, are the one exception).
- **No camera moves.** Every animation, `celebrate` included, keeps the bird at the same size and in the same spot on its stage. At the 40px pill the props carry a celebration: the turning rays, the sun hat on the black head, the coral blowout and the falling confetti read where a small hop or a zoom on the face did not.
- **Hungry means out of credits, and only that.** It's an error state with one cause: the user's monthly LLM allowance is used up. A missing API key is not hunger: the worker keeps its mood and its panel says AI features are off. Don't use it for a failed job, an empty list or a slow worker.
- **Props come and go inside the animation.** The rays, party hat, blowout and confetti exist only during `celebrate`: the rays fade in and out, the hat falls in from above the canvas, the confetti falls out past its bottom, and the hat and blowout pop away before the end. The stage is bare again when the next mood starts.

## 6. Do's and don'ts

**Do:**
- Use `<Magpie>` for every appearance, at the sizes in section 3.
- Put the full bird on a sky stage disc (the finds bird aside), and switch the sky's weather with the worker mood.
- Face the bird toward what it watches. By a counter that means facing left, on the counter's right.
- Let the mood carry the meaning, and keep the copy next to it plain.

**Don't:**
- Recolour, tint, outline, add a drop shadow to, stretch, rotate, or crop the head of the bird (the tip mark's built-in crop to its disc and the inline weekend, inline error and Pica speaks busts and the finds bird's feet are the exceptions). Never mirror it outside Pica speaks.
- Add speech bubbles (other than `MagpieSays`), accessories, text or props beyond the rig's own (worm and dirt, sun and moon, dizzy stars, the weekend's shirt and coconut drink, the celebration's rays, party hat, blowout and confetti, the hungry bird's rumble marks, and the tip mark's bulb). The shirt is worn in `weekend` only, the party hat in `celebrate` only. Never give the hungry bird food, a dish or anything to peck at: it pecks the bare ground.
- Zoom or scale the bird's canvas, with CSS or in the rig.
- Use the head on anything that isn't new or empty, or the full bird on sun outside the dashboard's finds box.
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
  - It also draws the `hungry` tummy `rumble` marks (`make_rumble()`): `RUMBLE_RADII` ink arcs round `RUMBLE_C` on the body, over the white belly. `HUNGRY_PECK` is the pose with the beak at the ground, `HUNGRY_HOVER` the pose between pecks and `HUNGRY_HITS` when each peck lands. The ground right under the beak is out of its reach unless the bird folds in half, so it pecks forward and down, a little way off, with the beak out over the sky; tipping the head further tucks the black beak against the black chest, where it disappears.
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
  - The official Spine runtimes are not used. Their licence requires a Spine Editor licence and doesn't fit this repo's AGPL-3.0.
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
