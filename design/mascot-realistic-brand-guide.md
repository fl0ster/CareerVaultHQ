# Pica mascot brand guide: the golden-hour magpie

This guide covers the **detailed** magpie: a painterly version of the same bird for the website and marketing art. It describes the character, the world it lives in, the colours, how brand colour is used on top of the art, and a prompt kit for generating new pictures that match.

The flat magpie in [`mascot-brand-guide.md`](mascot-brand-guide.md) stays the app's mascot and the source of truth for who the bird is. This guide only adds a richer way to draw it. If the two disagree about the character, the flat guide wins.

![Hero: the magpie flies over a misty pine valley at sunrise, carrying a glowing job posting](mascot/realistic/realistic-hero-flight-16x9.webp)

| | | |
|---|---|---|
| ![Perched on a pine branch with a glowing CV](mascot/realistic/realistic-perched-cv-4x3.webp) | ![Night variant: perched under the moon with a glowing gold key](mascot/realistic/realistic-night-key-4x3.webp) | ![Close-up portrait against the sunrise](mascot/realistic/realistic-spot-portrait-1x1.webp) |
| Perched with a CV (gemini-3-pro-image) | The key, night variant (gemini-3-pro-image) | Spot portrait (gpt-image-2) |

*The reference set. Every image above was generated with the prompt kit in section 8, unedited, and is the benchmark new art is judged against. The hero is also the style reference (image 2) for all other prompts. The section 4 hexes were sampled from the original website mock-up these were made to match. The prompts are logged in `mascot/prompts.md`.*

## 1. Scope

| Use it for | Don't use it for |
|---|---|
| The marketing website: hero, section illustrations, 404 and maintenance pages | Anything inside the app shell (top bar, sidebar, pages, dialogs, setup wizard) |
| README hero banner and docs cover images | Favicons, app icons, counters and status (always the flat bird or head mark) |
| Social and Open Graph cards, launch posts, blog headers | Small sizes. Below about 160px wide, the detail turns to mush: use the flat bird |
| Store and listing screenshots' backdrop art | Anywhere next to the flat bird in the same composition |

**One bird, two renderings.** The detailed magpie and the flat magpie are the same character. A viewer who knows one must recognise the other at a glance: same silhouette, same eye, same three colours. Never show both in one image or one viewport section.

## 2. The character, detailed

The silhouette and identity come from the flat D1 bird (`design/mascot/source/magpie-master.png`). The detailed version adds feathers, light and a little life.

**Anatomy checklist.** Every image must have all of these:

- **Head and back:** glossy blue-black (`#16161a` in shadow), a round head that's slightly large for the body. Friendly, but bird-like, not chibi.
- **Eye:** one big round white eye with a solid black pupil and a small white catchlight. The pupil looks at what the bird is going for: the find, the sun, or the headline. This eye is the single most important recognition feature. Never draw a small black bead eye.
- **Beak:** pointed, dark (magpie black), clearly breaking the head's outline. It may be open: to carry a find, or in an eager "found it!" call.
- **Belly:** clean white (`#fffdf9`), sharply separated from the black chest. Lit by the sun, it warms to cream (`#f2d4c9`), never grey.
- **Shoulder flash:** a white patch where the wing meets the body.
- **Wings:** layered flight feathers in deep cobalt (`#12338e`), shading to navy (`#0e2244`) in the shadows. They show a few painted highlights in a brighter feather blue (`#3a4fc8`) where light hits. Primaries are long and separated when spread.
- **Tail:** long, straight and graduated, in the same cobalt to navy. It's at least as long as the body.
- **Legs and feet:** thin and dark, with small curled claws. They may grip a find or tuck up in flight.

**Personality.** Curious, eager, a little proud of its find. It's a collector, not a thief: it carries things home carefully.

**Poses.**

| Allowed | Forbidden |
|---|---|
| Flying with wings spread, carrying a find (the hero pose) | Human gestures: thumbs up, waving a wing like a hand, pointing |
| Perched on a branch, looking at or holding a find | Clothes, hats, glasses, headsets, briefcases |
| Landing on a stack of papers or a branch | Holding a laptop, pen or phone like a person |
| Peeking from behind a frame edge or a branch | Angry, sad, sleeping or scared expressions (the `weekend` sunbed is app-only) |
| Close-up portrait with the find glinting in the eye | More than one magpie, or any other animal as a co-star |

## 3. Rendering style

A **painterly 2D illustration**, like a hand-painted animated-film background with a cel-shaded character on top.

- **Character:** clean, readable shapes with soft cel shading (one shadow tone and one highlight per area), a warm rim light along the top edges from the sun behind, and thin soft dark edges where the shapes need them. Feathers are suggested by a few grouped shapes, not drawn one by one.
- **Background:** soft brushwork and gradients, strong atmospheric perspective (each layer further back is lighter, hazier and more violet), and no outlines at all.
- **Light:** golden hour. The sun sits low behind or beside the bird, so the bird is backlit and rim-lit, and its find glows warmest in the frame.

**Unlike the flat guide**, gradients, soft light, glow and texture are allowed here, but only in this world. They never leak into the app UI.

**Never:** photoreal feathers, 3D or CGI renders, plastic or glossy toy shading, heavy grain or paper texture, thick black cartoon outlines, chibi or kawaii proportions, or blush cheeks.

## 4. The world: a golden-hour forest

The bird always lives in the same place: a quiet pine forest valley at sunrise, seen from the treeline. Build it in layers, back to front:

1. **Sky:** dusky lilac at the top, lightening toward the horizon.
2. **Sun:** a large, soft, pale cream disc low in the sky, with a warm amber glow. It sits behind or just beside the bird, so the bird is framed by its light.
3. **Clouds:** a few soft, rounded rose-lilac clouds lit warm on their sun side.
4. **Far hills:** soft periwinkle ridges fading into haze.
5. **Pine ranks:** two or three rows of misty slate-blue pines. The nearer, the darker and the more saturated.
6. **Mist:** a light, warm band of fog through the valley floor, where the headline sits.
7. **Foreground frame:** dark indigo leaves, ferns, branches and tree trunks on the left and right edges, and boulders at the bottom corners. Almost silhouettes, with a faint violet rim. They frame the scene and leave the centre open.

The centre third stays calm and low in detail: that's where type goes. Detail lives at the edges.

**Moods.** Dawn (the default) is the reference. Two variants use the same palette:

- **Dusk:** the sun is lower and warmer, and the foreground darker. Use it for footers and closing sections.
- **Night:** a pale moon replaces the sun, the sky deepens to the ink end of the palette, and there are a few small stars. Use it for dark-section art or "self-host / privacy" stories. The bird keeps its warm find glow: the find is the light.

**No:** cities, offices, desks, computers, other landscapes (beach, desert, snow), weather events or seasons that change the palette (no autumn reds, no spring greens).

### Palette

Sampled from the reference and snapped to existing tokens where one is close. These are targets for prompts and for retouching, not CSS tokens.

| Role | Name | Hex | Where |
|---|---|---|---|
| Sky | Dusk Lilac | `#7b7c9d` | top of the sky |
| Sky | Haze Lilac | `#a49aaf` | lower sky, far haze |
| Sky | Rose Cloud | `#cbb0b8` | clouds, warm haze near the sun |
| Light | Sun Cream | `#fbdcbe` | the sun disc and the brightest mist |
| Light | Glow Amber | `#edc491` | the sun's halo and warm rim light |
| Land | Far Hill | `#9093b3` | distant ridges |
| Land | Pine Slate | `#495471` | middle pine ranks |
| Land | Pine Deep | `#2e3853` | nearer pines and the misty valley floor |
| Land | Forest Ink | `#121725` | foreground leaves, trunks and rocks (close to `tip-bg #110f26`) |
| Bird | Magpie black | `#16161a` | head, back, chest, beak, legs |
| Bird | Magpie white | `#fffdf9` | belly, shoulder flash, eye; warms to `#f2d4c9` in the sunlight |
| Bird | Magpie blue | `#12338e` | wing and tail |
| Bird | Feather shadow | `#0e2244` | wing and tail shadows |
| Bird | Feather highlight | `#3a4fc8` | sparing painted highlights on the wing (`accent`) |
| Find | Find Glow | `#fde8a0` | the glowing paper or object (close to `sun-bg #fdf0c9`) |
| Find | Marigold Sun | `#f8c64a` | the find's rays and sparkles, CTA and headline highlight (`sunset-sun`) |

**Proportions.** By area, a picture is about **70% cool** (lilacs, periwinkles, slate-blues and ink), **25% warm light** (sun cream, amber glow, rose cloud and mist) and **under 5% Marigold Sun**. The sun yellow is for the find and nothing else in the art.

## 5. Brand colour on top of the art

The art is the stage. The UI on top of it follows [`DESIGN.md`](../DESIGN.md), in its **Sunset** form, because the art's middle and lower thirds are dark.

**The Two Lights Rule still holds.**

- **Sun yellow** means "press this" and "this is new". On a marketing page, that's the primary CTA pill, the one highlighted headline line, and, inside the art, the find. Nothing else is yellow.
- **Feather blue** means "you are here": links, focus rings and active nav. On the dark art, use `sunset-accent` (`#97aaff`) for link text.

**The One Sun Rule.** Each viewport has at most one sun pill (`Get started`). Every other action is a ghost or text link ("Learn more"), or the nav's quiet items. The header's sun pill and the hero's sun pill count as one if they do the same thing.

**Type over art.**

| Element | Font | Colour |
|---|---|---|
| Headline | Bricolage Grotesque, 760–800, tight tracking (-0.04em) | `sunset-text-h` `#f5f1ff` |
| Headline highlight (one line, the promise) | same | Marigold Sun `#f8c64a` |
| Lead paragraph | Plus Jakarta Sans 400–500 | `sunset-text` `#b9b2da` or lighter |
| Nav items | Plus Jakarta Sans 550–650 | `sunset-text-h` |
| CTA pill | Plus Jakarta Sans 650 on `sunset-sun` | **Sun Ink** `on-sun` `#2b2006`, never white |

**Contrast.**

- Text sits only on the misty or dark zones of the art, never over the sun disc, the bird or a bright cloud.
- If the art behind the text isn't dark enough for 4.5:1 body text, add a soft vertical scrim toward Forest Ink (`#121725`) under the text block rather than darkening the whole picture.
- Text never gets a drop shadow or an outline.

**The logo over art.** The white bird mark and the "pica" wordmark sit top left, in `sunset-text-h`. Keep clear space equal to the wordmark's x-height on every side, and keep it off busy foliage. Never place the full-colour flat bird as a logo on the painted art.

**Below the hero.** Sections after the hero go back to the flat Pica system: solid Sunset or Sunrise grounds, pills, curved cards and no shadows. Painted art reappears only as framed spot illustrations, or as one full-bleed closing band. Don't paint the whole page.

## 6. Props: the finds

A magpie collects shiny things. In Pica's story, the shiny things are career finds. Each image has **one** find, and it's the warmest, brightest thing in the frame.

| Find | Looks like | Story |
|---|---|---|
| Job posting | a cream sheet with a bold "JOB" title and a few amber lines, glowing | finding new jobs (the hero) |
| CV | a cream sheet with "CV", a little photo square and lines | generating a tailored CV |
| Offer | a folded letter with a star seal | the accepted offer, a win |
| Key | a small sun-gold key | privacy, self-hosting, "your vault" |
| Stack of papers | a neat, tied bundle of sheets | your whole career history, stashed |
| Sparkle | a small four-pointed glint | anything new; also usable alone |

- The find glows Find Glow (`#fde8a0`) with Marigold Sun (`#f8c64a`) edges and three to five short ray strokes, the "it's shiny!" sign.
- Text on a find is **one short word**: JOB, CV or OFFER. No other text in the art. All other copy is live HTML.
- The bird carries the find in its beak, or in its beak and claws together. A heavier find (a stack) is landed on, not carried.
- Falling leaves and a loose feather are the only other moving bits allowed, for a sense of motion.

**Never:** real company names or logos, screenshots of real UIs, money or banknotes, trophies, rockets or other startup clichés.

## 7. Compositions and formats

| Format | Size / aspect | Bird | Text-safe zone |
|---|---|---|---|
| Website hero | 16:9, at least 2560×1440 (and a 21:9 crop) | upper middle, 20–35% of the frame's width, flying toward the headline or right | centre and lower half, over mist |
| Mobile hero | 9:16 crop of the hero, or a separate 3:4 | upper third, about 60% of the width | lower half |
| Section spot | 1:1 or 4:3, 1200px+ | centred, 40–60% of the width | none: the art stands beside text, not under it |
| Open Graph / social card | 1200×630 | right third | left half, for the title |
| README banner | 3:1, 1800×600 | right of centre | left half or none |
| Social square / story | 1:1 1080 / 9:16 1080×1920 | upper middle | lower third |

- The bird faces and flies **toward** the content it relates to: the headline, the CTA, or into the page. In a left-aligned layout it faces right.
- The sun sits behind the bird's upper body, so the head reads against light.
- Keep the bird and its find fully inside the frame, with clear space of at least a quarter of the bird's size. Only foliage may bleed off the edges.
- Leave room for the header: no important detail in the top 10% of a hero.

## 8. Generation kit

Each prompt has four parts, in this order:

1. the **reference line**;
2. the **master style block**;
3. one **scene**;
4. the **avoid list**.

Pass two reference images, in this order:

- **image 1:** `design/mascot/source/magpie-master.png`, the character;
- **image 2:** `design/mascot/realistic/realistic-hero-flight-16x9.webp`, the style and world. Leave this one out when regenerating that hero itself.

For a public repo, raw GitHub URLs work as reference URLs. The reference set at the top of this guide was made with this exact kit.

### Reference line

> Image 1 is the character reference: keep its identity (big white eye with black pupil, dark pointed beak, black head and chest, white belly and shoulder patch, deep blue wing and long straight tail) but repaint it in the detailed style below; do not copy its flat style or background. Image 2 is the style and world reference: match its painting style, light, palette and darkness, but not its composition.

Drop the second sentence when there's no image 2.

### Master style block

> Original mascot character: a friendly magpie bird, painted as a high-quality 2D illustration in the style of a hand-painted animated-film background with a cel-shaded character. The magpie has a glossy blue-black head and back (#16161a), a slightly large round head, one big round white eye with a solid black pupil and a small catchlight, a pointed dark beak that breaks the head's outline, a bright clean white belly (#fffdf9, warmed to cream #f2d4c9 where the sun hits, never grey or lilac) sharply separated from the black chest, a white shoulder patch, layered deep cobalt-blue wing and tail feathers (#12338e) shading to navy (#0e2244) with a few brighter blue highlights (#3a4fc8), a long straight graduated tail, and thin dark legs with small claws. Bird-like proportions, curious and eager expression, no outlines except thin soft dark edges on the bird. Setting: a quiet misty pine forest valley at golden-hour sunrise. Dusky lilac sky (#7b7c9d to #a49aaf), a large soft pale cream sun (#fbdcbe) with a warm amber glow (#edc491) low behind the bird, a few rose-lilac clouds (#cbb0b8), periwinkle distant hills (#9093b3), dense ranks of tall slate-blue pines (#495471, #2e3853) filling the valley and fading into haze with strong atmospheric perspective, a thin warm mist band behind the nearest trees, and near-black indigo foreground leaves, ferns, branches, tree trunks and boulders (#121725) framing the left and right edges and bottom corners as almost-silhouettes with a faint violet rim. Value structure: the image is moody and mostly mid-to-dark; the only bright area is the sun and the sky around the bird, and the lower half darkens to deep slate-indigo (#2e3853 to #121725) so white headline text placed over it would read clearly. The bird is backlit and rim-lit by the sun. Its find glows warm yellow (#fde8a0 with #f8c64a rays). About 70% cool lilac and blue tones, 25% warm light, under 5% yellow. Calm, low-detail centre.

### Scenes

- **Hero, flight with a job.** The magpie flies from left to right across the upper middle of a wide 16:9 frame, wings spread wide, beak open, carrying a glowing cream sheet of paper with the bold word "JOB" and a few lines on it, held in its beak and claws, with short yellow ray strokes. The sun is directly behind its upper body. A few leaves are falling. The lower half is a dark, misty, low-detail pine valley for a headline.
- **Perched with a CV.** The magpie perches on a pine branch on the right third, looking down with curiosity at a glowing sheet labelled "CV" held under one foot; its eye and beak point at the sheet. The left half is calm sky and mist.
- **Landing on the stash.** The magpie lands with wings raised on a neat tied stack of cream papers on a mossy rock in the foreground, looking pleased. Square 1:1 composition, centred.
- **The key (privacy and self-hosting).** Night variant: a pale moon instead of the sun, the sky deepened toward ink (#121725), and a few small stars. The magpie perches holding a small glowing gold key in its beak, which is the warmest light in the scene.
- **The offer (a win).** The magpie flies upward toward the sun with a folded letter sealed with a gold star, with sparkles around it. Triumphant but gentle.
- **Spot portrait.** A close-up of the magpie's head and shoulders, three-quarter view facing right, a gold sparkle reflected in its big white eye, with a soft blurred forest and sun glow behind. 1:1.
- **Cut-out for layering.** The same character and pose as the scene, alone on a flat chroma-green background (#00ff00) with no forest, no glow on the background and no shadow, for keying out.

### Avoid list

> No text other than the single word on the prop. No logos, no watermark, no signature, no UI, no frame. No photorealism, no 3D render, no CGI, no plastic toy look, no thick black outlines, no chibi or kawaii proportions, no blush cheeks, no small black bead eyes, no yellow or orange beak or feet, no purple or teal feathers, no extra birds or animals, no humans, no clothes or accessories on the bird, no city, office or computers, no autumn reds or spring greens, no lens flare, no heavy grain, no pastel washed-out look, no light or lilac foreground, no grey belly.

### Model notes

- **Default to `google/gemini-3-pro-image`** (through OpenRouter, at 2K). In testing it held the character, the palette and the dark value structure on every scene: dawn, perched and night. It's about $0.14 per image.
- **`openai/gpt-image-2`** keeps the character just as well and paints softer, finer feathers. But in testing it warmed the sun toward yellow, dropped small details such as the eye sparkle, and was capped at 1024px for 1:1. Use it for close-ups and character fixes, then check the yellow budget. It's about $0.03 per image.
- **What the first test showed** (the kit without the value-structure sentence): the picture came out pastel and light, the belly greyed toward lilac, and the pines thinned out. The master block's value-structure sentence and the "never grey or lilac" belly note fix this. Don't remove them.
- **Watch the gaze.** The models sometimes point the eye away from the find. Say where the eye looks in the scene.
- Ask for the target aspect ratio directly (16:9, 1:1, 9:16) at the highest size offered, then upscale and retouch. Don't crop a square into a hero.
- Generate the bird and the world together for heroes (the light has to match). Use the chroma-green cut-out only for layered parallax or for reusing one bird on several backgrounds.
- Never prompt with, or reference, another brand's mascot or a named studio's style. Describe the look instead, as the blocks above do.
- **Log every committed image** in `design/mascot/prompts.md` under a "Golden-hour (marketing)" section, the same way as the flat rounds: file, model, reference images and the full prompt.

## 9. Assets

| What | Where |
|---|---|
| Reference set and approved masters | `design/mascot/realistic/` (`realistic-hero-flight-16x9.webp` is the style reference) |
| Website-ready exports | the website's own asset folder, never `frontend/src` |

- **Names:** `realistic-<scene>-<aspect>.webp`, for example `realistic-hero-flight-16x9.webp` and `realistic-spot-portrait-1x1.webp`. Cut-outs end in `-cutout.png`.
- **Formats:** WebP or AVIF for the web, at 2× the largest displayed size, plus a 1× fallback for heroes. Cut-outs are transparent PNG. Key them from chroma green the same way `design/mascot/tools/cut_scenes.py` does, but without its flat-palette re-fill, which would destroy the shading.
- **Retouch before committing:**
  - fix any garbled letters on the find;
  - check the eye (round and white, with a black pupil) and the beak (dark and pointed);
  - remove stray extra feet, birds or text;
  - check the palette against section 4. A wing drifting purple or a sky drifting to green is the most common miss.
- **On the page:**
  - every picture gets alt text that describes the scene ("A magpie flies over a misty forest at sunrise, carrying a glowing job posting");
  - parallax or drifting leaves must stop under `prefers-reduced-motion: reduce`;
  - load the hero eagerly at a sensible size and everything else lazily.

## 10. Do's and don'ts

**Do:**

- Keep the bird instantly recognisable as the flat Pica magpie: same eye, same three colours, same long tail.
- Light every scene from a low golden-hour sun behind the bird, and make the find the warmest point.
- Keep the centre calm and put the detail in the frame.
- Use sun yellow for the find, one headline line and one CTA, and nothing else.
- Switch back to the flat Pica system below the hero.

**Don't:**

- Use the detailed bird inside the app, at small sizes, or next to the flat bird.
- Paint photoreal feathers, chibi proportions, blush, or a yellow beak or feet.
- Recolour the wing purple, teal or sky-blue, or tint the whole bird with the scene's colour grading.
- Put text over the sun disc or the bird, or give text a drop shadow.
- Add a second sun pill, a second find, a second bird, or any baked-in text beyond the find's one word.
- Change the world: no cities, offices, seasons or other landscapes.
