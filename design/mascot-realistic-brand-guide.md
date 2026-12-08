# Pica mascot brand guide: the golden-hour magpie

This guide covers the **painted** magpie: a stylized, more detailed version of the same bird for the website and marketing art. It describes the character, the world it lives in, the colours, how brand colour is used on top of the art, and a tested prompt kit for generating new pictures that match.

The flat magpie in [`mascot-brand-guide.md`](mascot-brand-guide.md) stays the app's mascot and the source of truth for who the bird is. This guide only adds a richer way to draw it. If the two disagree about the character, the flat guide wins.

**The look in one line:** a whimsical, expressive cartoon bird built from big simple shapes and mostly flat colours, painted with soft gradients that give it volume, in a painted golden-hour forest. It's halfway between a flat cartoon and a painting, never realistic.

![Hero: the magpie flies over a misty pine valley at sunrise, shouting with joy and carrying a glowing job posting](mascot/realistic/realistic-hero-flight-16x9.webp)

| | | |
|---|---|---|
| ![Perched on a branch, delighted by a glowing CV](mascot/realistic/realistic-perched-cv-4x3.webp) | ![Night variant: perched under the moon with a glowing gold key](mascot/realistic/realistic-night-key-4x3.webp) | ![Close-up portrait, shouting happily against the sunrise](mascot/realistic/realistic-spot-portrait-1x1.webp) |
| Perched with a CV (gemini-3-pro-image) | The key, night variant (gemini-3-pro-image) | Spot portrait (gpt-image-2) |

*The reference set. Every image above was generated with the prompt kit in section 8 and committed unedited. It's the benchmark new art is judged against. The hero is also the style reference (image 2) for every other prompt. The prompts and the calibration runs are logged in `mascot/prompts.md`.*

## 1. Scope

| Use it for | Don't use it for |
|---|---|
| The marketing website: hero, section illustrations, 404 and maintenance pages | Anything inside the app shell (top bar, sidebar, pages, dialogs, setup wizard) |
| README hero banner and docs cover images | Favicons, app icons, counters and status (always the flat bird or head mark) |
| Social and Open Graph cards, launch posts, blog headers | Small sizes. Below about 160px wide, the painting turns to mush: use the flat bird |
| Store and listing screenshots' backdrop art | Anywhere next to the flat bird in the same composition |

**One bird, two renderings.** The painted magpie and the flat magpie are the same character. A viewer who knows one must recognise the other at a glance: same silhouette, same eye, same three colours. Never show both in one image or one viewport section.

## 2. The character

The identity comes from the flat D1 bird (`design/mascot/source/magpie-master.png`). The painted version keeps its cartoon simplicity, and adds volume, light and a lot more expression.

**Anatomy checklist.** Every image must have all of these:

- **Body:** plump and chunky, with a full round chest. It's clearly a bird shape with a chest, back and tail, not a ball and not a realistic songbird.
- **Head and back:** a big round head and glossy black (`#16161a`) plumage with a soft blue sheen in the light.
- **Eye:** one **huge** round white eye with a large solid black pupil and a white catchlight. It's the face's main feature and carries the expression. Never draw a small eye or a bead eye.
- **Beak:** chunky, pointed and dark, clearly breaking the head's outline. It's usually open: in a happy shout, an excited "ooh", a grin, or holding a find.
- **Belly:** a big egg-shaped white (`#fffdf9`) belly, cleanly separated from the black chest. In sunlight it warms to cream (`#f2d4c9`), never grey or lilac.
- **Shoulder flash:** a white patch where the wing meets the body.
- **Wings:** big, built from a few large, rounded, simple feather shapes in deep saturated cobalt (`#12338e`) shading to navy (`#0e2244`). A lighter blue (`#3a4fc8`) appears only along the top edges where light catches. Spread, they make most of the silhouette.
- **Tail:** long, made of three or four simple deep-cobalt feathers.
- **Legs and feet:** thin and dark, with small curled claws.

**Personality.** Whimsical, eager and very expressive. It's the star of its own animated film: delighted by every find, proud of its collection, curious about everything. It's a collector, not a thief, and carries things home carefully.

**Expressions.** Show the emotion with the whole body, not just the face.

| Expression | Eye | Beak | Body |
|---|---|---|---|
| Found it! (the default) | wide open | wide open, shouting | wings up, leaning forward |
| Delighted "ooh" | wide, looking at the find | slightly open | leaning toward the find |
| Proud | wide, looking at the viewer | closed, holding the find | chest puffed out |
| Curious | wide, with a little head tilt | slightly open in a grin | still, head cocked |

**Poses.**

| Allowed | Forbidden |
|---|---|
| Flying with wings spread high, carrying a find (the hero pose) | Human gestures: thumbs up, waving a wing like a hand, pointing |
| Perched on a branch, looking at or holding a find | Clothes, hats, glasses, headsets, briefcases |
| Landing on a stack of papers or a branch | Holding a laptop, pen or phone like a person |
| Peeking from behind a frame edge or a branch | Angry, sad, sleeping or scared expressions (the `weekend` sunbed is app-only) |
| Close-up portrait, shouting or grinning | More than one magpie, or any other animal as a co-star |

## 3. Rendering style

**Halfway between a flat cartoon and a painting.**

- **Shapes:** bold, simple and slightly exaggerated, like a cartoon.
- **Colour:** every shape keeps one flat local colour.
- **Volume:** shapes are painted with soft gradient shading (two or three values per shape), so they read as round, like a digital painting.
- **Light:** painted, warm and soft. There's a warm rim light wherever the sun hits, against cool shadows.

**Art-direction touchstone.** The look is close to the painted character art of stylized team-based games such as *Team Fortress 2*, itself drawn from mid-century commercial illustration. That means:

- exaggerated, readable silhouettes;
- flat colour blocks with painted gradients;
- warm-against-cool light;
- impressionistic painted backgrounds.

This is a direction for people, not a prompt: never name a game, studio or artist in a prompt. Section 8 describes the look in plain words instead.

- **Character:** a slim, soft, dark contour. No feather texture, no feather barbs and no fine detail. Feathers are a few big shapes.
- **Background:** broad, soft brush strokes and simple shapes. Pines are soft cone silhouettes, clouds are round and puffy, and atmospheric perspective is strong. There are no outlines.
- **Light:** golden hour. The sun sits low behind or beside the bird, so the bird is backlit and rim-lit, and its find glows warmest in the frame.

**Unlike the flat guide**, gradients, soft light, glow and painted texture are allowed here, but only in this world. They never leak into the app UI.

**The two ways it goes wrong** (both seen while calibrating the kit):

- **Too realistic:** natural magpie proportions, a small eye, layered feather detail, a wildlife-painting look. This was the first version of this guide. The fix is the huge eye, the plump body and "no feather texture".
- **Too flat:** vector clip-art with hard flat fills, thick orange rim outlines, a small head and a busy background. The fix is "every shape is painted with soft gradient shading that gives it round volume".

**Never:**

- photoreal or detailed feathers;
- 3D or CGI renders, or plastic toy shading;
- flat vector clip-art;
- thick outlines;
- chibi or kawaii sticker proportions, a ball-shaped body, or blush cheeks;
- heavy grain.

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

**Moods.** Dawn (the default) is the hero. Two variants use the same palette:

- **Dusk:** the sun is lower and warmer, and the foreground darker. Use it for footers and closing sections.
- **Night:** a pale moon replaces the sun, the sky deepens to the ink end of the palette, and there are a few small stars. Use it for dark-section art or "self-host / privacy" stories. The bird keeps its warm find glow: the find is the light.

**No:** cities, offices, desks, computers, other landscapes (beach, desert, snow), weather events or seasons that change the palette (no autumn reds, no spring greens).

### Palette

Sampled from the original website mock-up that inspired this style, and snapped to existing tokens where one is close. The reference set above was generated from these values. These are targets for prompts and for retouching, not CSS tokens.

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

> Image 1 is the character reference: keep its identity (huge white eye with black pupil, dark pointed beak, black head and chest, white belly and shoulder patch, deep blue wing and long straight tail) and its cartoon simplicity, but repaint it in the stylized painted style below; do not copy its flat vector look or background. Image 2 is the style and world reference: match its painting style, character design, light, palette and darkness exactly, but not its composition.

Drop the second sentence when there's no image 2.

### Master style block

It has three paragraphs: style, character and world. Paste them together.

> Style: stylized painted key art for an animated film or a stylized game, halfway between a flat cartoon and a painting. Shapes are bold, simple and exaggerated, like a cartoon, but every shape is painted with soft gradient shading that gives it round volume, like a digital painting, and the light is painted, warm and soft. Mostly flat local colours with smooth painted value changes; no fine texture, no feather barbs, no line-art look, no flat vector clip-art look. A slim soft dark contour on the character, and a soft warm rim light where the sun hits it. Influence: mid-century commercial illustration and stylized game promo paintings with exaggerated, appealing character shapes.
>
> The magpie, a whimsical and very expressive cartoon character: a plump, chunky bird body with a full round chest, clearly a bird shape and not a ball; a big round head; one huge round white eye with a large solid black pupil and a white catchlight, wide with excitement; a chunky pointed dark beak; a big egg-shaped white belly (#fffdf9, warm cream #f2d4c9 in the sunlight, never grey or lilac) cleanly separated from the black chest; a white shoulder patch; glossy black head and back (#16161a) with a soft blue sheen; big wings made of a few large rounded feather shapes, painted in deep saturated cobalt (#12338e) shading to navy (#0e2244), with a lighter blue (#3a4fc8) only along the top edges where light catches; a long tail of three or four simple deep-cobalt feathers; thin dark legs with small curled claws. Full of personality, like the star of an animated film.
>
> The world: a quiet pine forest valley at golden-hour sunrise, painted with soft broad brush strokes and simple shapes, like an animated-film background. Dusky lilac sky (#7b7c9d at the top to #a49aaf), a large soft pale cream sun disc (#fbdcbe) with a big warm amber glow (#edc491) behind the bird, a few soft rounded rose-peach clouds (#cbb0b8), periwinkle distant hills (#9093b3), slate-blue pine silhouettes (#495471, #2e3853) fading into haze with strong atmospheric perspective, a warm mist band behind the nearest trees, and near-black indigo foreground leaves, branches, tree trunks and boulders (#121725) framing the edges and bottom corners as near-silhouettes. Value structure: moody and mostly mid-to-dark; the only bright area is the sun and the sky around the bird; the lower half darkens to deep misty slate-indigo (#2e3853 to #121725) and stays simple so white text over it reads clearly. The bird is backlit by the sun. Its find glows warm yellow (#fde8a0 with #f8c64a rays). About 70% cool lilac and blue tones, 25% warm light, under 5% yellow.

### Scenes

Each scene says what the bird does, how it feels and where its eye looks. Scenes marked *tested* produced the reference set.

- **Hero, flight with a job** *(tested)*. The magpie flies to the right across the upper middle of a wide 16:9 frame in a big dynamic flap: both wings spread wide and raised high above its body, so the two big blue wings make most of its silhouette against the sun; long tail streaming behind. Body, head and beak face right in the direction of flight; beak open in an excited shout, eye wide. It carries one flat, chunky, glowing cream sheet of paper (not a scroll) with the bold word "JOB" and a few lines on it, gripped at the tip of its beak and steadied by its claws, with a few short yellow ray strokes. The sun is directly behind its upper body. Two or three leaves drift down. The lower half is a dark, misty, low-detail pine valley for a headline.

  *Add to the avoid list:* no folded wings, no head turned backwards.
- **Perched with a CV** *(tested)*. The magpie perches on a dark pine branch on the right third of a 4:3 frame, wings folded neatly at its sides, leaning forward and looking down with wide-eyed delight at one flat glowing cream sheet of paper labelled "CV", with a few lines on it, held under one foot; its eye and beak point at the sheet, beak slightly open in an excited "ooh". The sun glows behind its head. The left half is calm sky, hills and mist.
- **The key, night variant** *(tested)*. A night variant of the same world: a pale cream moon replaces the sun, kept smaller and cooler than the sun so the key stays the warmest light; the sky deepens from navy-indigo to ink (#121725) with a few small soft stars, and the pines and mist turn cool moonlit slate-blue. The magpie perches on a dark branch in the left half of a 4:3 frame, wings folded, chest puffed out proudly, holding a small chunky glowing gold key in its beak, with a few short yellow ray strokes. Its eye is wide and pleased, looking toward the viewer. The right half is calm night sky and misty valley.

  *Avoid list:* "No text at all" replaces the first sentence.
- **Spot portrait** *(tested)*. A close-up portrait of the magpie's head and shoulders in a 1:1 frame, three-quarter view facing right, the huge eye sparkling with a tiny gold glint, beak slightly open in a delighted grin, a little head tilt full of curiosity. Behind it, a soft out-of-focus painted forest and the warm sun glow framing its head.

  *Avoid list:* "No text at all" replaces the first sentence.
- **Landing on the stash.** The magpie lands with wings raised high on a neat tied stack of chunky cream papers on a mossy boulder in the foreground of a 1:1 frame, beak open in a proud "ta-da", eye wide. Centred.
- **The offer (a win).** The magpie flies upward toward the sun in a joyful spiral, wings spread high, beak wide open, carrying a folded cream letter sealed with a gold star, with a few sparkles around it.
- **Cut-out for layering.** The same character and pose as the scene, alone on a flat chroma-green background (#00ff00) with no forest, no glow on the background and no shadow, for keying out.

### Avoid list

> No text other than the single word on the prop. No logos, no watermark, no signature, no UI, no frame. No photorealism, no realistic feathers or feather texture, no realistic bird proportions, no wildlife illustration look, no flat vector clip-art, no 3D render, no CGI, no plastic toy look, no thick outlines, no chibi or kawaii sticker style, no round ball body, no blush cheeks, no small eyes, no yellow or orange beak or feet, no pale, pastel, purple or teal feathers, no extra birds or animals, no humans, no clothes or accessories, no city, office or computers, no autumn reds or spring greens, no lens flare, no heavy grain, no washed-out look, no light foreground, no grey belly, no busy background.

### Model notes

- **Default to `google/gemini-3-pro-image`**, through OpenRouter at 2K, for about $0.14 per image. With the hero as image 2, it held the character, the style and the palette on every scene it was given.
- **`openai/gpt-image-2`** matches the style well for close-ups, for about $0.03 per image. But it warms the sun toward yellow, drops small details such as the eye glint, and is capped at 1024px for 1:1. Use it for spots and portraits, then check the yellow budget.
- **Calibration.** The hero took four runs, all logged in `mascot/prompts.md`. Each run fixed one miss:

  | Run | What came out | What fixed it |
  |---|---|---|
  | 1 | right style, but the head turned back and the wings were pale pastel blue | "body, head and beak all facing right", "deep saturated cobalt … never pale" |
  | 2 | flat vector clip-art: thick orange rims, a busy background, a small eye | the "halfway between a flat cartoon and a painting" style paragraph |
  | 3 | the right balance, but a ball body with tucked wings | "clearly a bird shape and not a ball", "both wings spread wide and raised high" |
  | 4 | **accepted** as the hero | |

  Expect to need two or three runs for a new hero composition. Scenes that pass the hero as image 2 usually land on the first run.
- **Watch the gaze and the direction.** Say where the eye looks and which way the bird faces in every scene. Unprompted, the models turn the head back or look away from the find.
- **Watch the night light.** In the night scene the moon came out large and bright and competed with the key. The scene text now asks for a smaller, cooler moon.
- Ask for the target aspect ratio directly (16:9, 1:1, 9:16) at the highest size offered, then upscale and retouch. Don't crop a square into a hero.
- Generate the bird and the world together for heroes, because the light has to match. Use the chroma-green cut-out only for layered parallax, or for reusing one bird on several backgrounds.
- Pin image 2 to a commit (`raw.githubusercontent.com/<owner>/<repo>/<sha>/…`). Branch URLs can serve a cached older image for a few minutes after a push.
- Never prompt with, or reference, another brand's mascot or a named game, studio or artist. Describe the look instead, as the blocks above do.
- **Log every committed image** in `design/mascot/prompts.md` under the "Golden-hour (marketing)" section: file, model, reference images and any changes to the kit's text.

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
- Make it whimsical and expressive: a huge eye, an open beak, and a body that acts out the feeling.
- Keep shapes simple and colours mostly flat, with painted shading for volume.
- Light every scene from a low golden-hour sun behind the bird, and make the find the warmest point.
- Keep the centre calm and put the detail in the frame.
- Use sun yellow for the find, one headline line and one CTA, and nothing else.
- Switch back to the flat Pica system below the hero.

**Don't:**

- Use the painted bird inside the app, at small sizes, or next to the flat bird.
- Paint realistic feathers or bird proportions, or slide into flat vector clip-art.
- Draw chibi or ball-shaped bodies, blush, or a yellow beak or feet.
- Recolour the wing purple, teal or sky-blue, or tint the whole bird with the scene's colour grading.
- Put text over the sun disc or the bird, or give text a drop shadow.
- Add a second sun pill, a second find, a second bird, or any baked-in text beyond the find's one word.
- Change the world: no cities, offices, seasons or other landscapes.
