# Mascot generation log

Every image-model call that produced a committed mascot asset is recorded here. That makes the art reproducible, or at least easy to re-direct. All calls went through OpenRouter.

Shared style brief:
- kawaii transit-card-mascot simplicity;
- a chubby egg or ball body, tiny dot eyes and blush cheeks;
- flat fills;
- magpie markings simplified into big shapes.

The prompts never name an existing character.

Palette given to every prompt:

| Role | Hex |
|---|---|
| ink navy (head, back) | `#1f2142` |
| white (belly, shoulder) | `#fffdfa` |
| cobalt (wing, tail) | `#3557d6` |
| violet (wing, tail tip) | `#7d5ce8` |
| cheek | `#f7aaa0` |
| sun (accent, optional) | `#f6b829` |
| background | `#f4f0f8` |

## Concepts (`concepts/`)

### A: `concept-a.webp` (google/gemini-3-pro-image, 1:1, 1K)
> Original mascot character design: an adorable, minimalist magpie bird. Style: Japanese kawaii mascot illustration, extremely simple shapes, a chubby round egg-shaped body that is wider at the bottom, almost no neck, tiny solid black dot eyes set wide apart, small soft rosy blush ovals (#f7aaa0) on the cheeks, a tiny short dark triangular beak, two small stubby grey feet. Magpie markings simplified into big flat shapes: deep ink-navy (#1f2142) head and back, a large clean white (#fffdfa) belly bib, a white shoulder patch, a short rounded wing in iridescent cobalt blue (#3557d6) shading into violet (#7d5ce8), and a long elegant tail feather in the same cobalt-to-violet. Flat colour fills with very gentle soft shading only, crisp clean edges, no outlines or very thin dark outline, no texture. Front three-quarter view, standing, full body, centered, lots of empty space around it. Plain flat pale lilac background (#f4f0f8). No text, no logo, no props.

### B: `concept-b.webp` (openai/gpt-image-2, 1:1, 1K)
> Original mascot character design: an adorable, minimalist magpie bird for a friendly productivity app. Style: cute Japanese transit-card mascot aesthetic, flat vector-like illustration, very few shapes. Body is a plump soft rounded bean / egg shape, sitting upright, head merged into body. Tiny round black dot eyes, small pink blush cheeks (#f7aaa0), a very small dark beak. Simplified magpie colouring as clean flat blocks: ink-navy (#1f2142) cap, back and face mask; a big white (#fffdfa) tummy; a small white shoulder patch; a stubby rounded wing in glossy cobalt blue (#3557d6) with a violet (#7d5ce8) tip; a long, slightly upturned tail in cobalt blue to violet; two tiny grey feet. Gentle cheerful expression, slight head tilt. Flat colour with at most one soft subtle shade per shape, smooth crisp edges, no outlines, no texture, no gradients on the background. Full body, centered, generous margin. Plain flat pale lilac background (#f4f0f8). No text, no props.

### C: `concept-c.webp` (google/gemini-3-pro-image, 1:1, 1K)
> Original mascot character design: an adorable, minimalist, colourful magpie bird seen in side profile facing right, for a friendly app. Style: soft Japanese kawaii mascot, ultra-simple geometric shapes, flat colours. A very round, almost spherical chubby body like a little ball, head and body one shape. One tiny black dot eye with a small white highlight, one soft pink blush oval (#f7aaa0) below it, a small warm sun-yellow (#f6b829) beak, two tiny sun-yellow stick feet. Simplified magpie markings: ink-navy (#1f2142) head, back and nape; a big white (#fffdfa) belly curving up to the cheek; a white shoulder stripe; a small rounded wing in shiny cobalt blue (#3557d6) with a violet (#7d5ce8) lower edge; a long straight tail sticking out behind and slightly up, cobalt blue fading to violet. Happy, curious, gentle. Flat fills, one subtle soft shade per shape at most, clean smooth edges, no outline, no texture. Full body, centered, generous margins. Plain flat pale lilac background (#f4f0f8). No text, no props.

### D: `concept-d.webp` (openai/gpt-image-2, 1:1, 1K)
> Original mascot character design: an adorable minimalist magpie bird as a friendly sticker-style mascot. Style: clean flat vector, soft thick rounded dark-navy outline (#1f2142) around every shape, bold cheerful colours, very simple. Short and plump: a big round head on a small round body (2-heads-tall chibi proportions), facing the viewer, standing upright with wings slightly open as if saying hello. Two tiny shiny black bead eyes with white highlights, rosy pink cheeks (#f7aaa0), a little dark grey beak, small sun-yellow (#f6b829) feet. Simplified magpie colours: ink-navy (#1f2142) head and back, white (#fffdfa) belly and white shoulder patches, wings in glossy cobalt blue (#3557d6) with violet (#7d5ce8) tips, a long tail fanning to one side in cobalt and violet. Flat colour, one soft shade per shape at most, no texture. Full body, centered, generous margin. Plain flat pale lilac background (#f4f0f8). No text, no props.

## Round 2: iterations on B (reference image 1 = `concept-b.webp`)

The brief changed after review:
- the body is black;
- the beak sticks out of the body outline;
- the eyes are white with black pupils.

### B1: `concept-b1.webp` (openai/gpt-image-2)
> Redraw the magpie mascot from image 1, keeping its plump bean body, head tilt, big white tummy, cobalt blue wing with violet tip, upturned cobalt-violet tail, pink cheeks, grey feet, flat no-outline style and pale lilac background (#f4f0f8). Changes: 1) the dark parts of the body (head, back, face) are now soft black (#16161d) instead of navy. 2) The beak is a small dark grey triangle that sticks OUT of the body silhouette at the side of the face, breaking the outline of the head like a real bird's beak in three-quarter view, not drawn inside the face. 3) The eyes are white round eyes (#ffffff) each with a solid black pupil dot inside. Keep everything else minimal, flat and adorable. Full body, centered, generous margin. No text, no props.

### B2: `concept-b2.webp` (openai/gpt-image-2)
> Variation of the magpie mascot from image 1, same flat minimalist kawaii style, no outlines, pale lilac background (#f4f0f8). The body is a rounder, chubbier egg, and all dark plumage (head, back, face) is soft black (#16161d). The face is turned in three-quarter view to the left, so a small pointed sun-yellow (#f6b829) beak protrudes out beyond the head silhouette. Two big white oval eyes with black pupil dots looking slightly up, cute and curious, pink blush cheeks (#f7aaa0). Big white (#fffdfa) tummy, white round shoulder patch, stubby cobalt blue (#3557d6) wing with a violet (#7d5ce8) tip, a long upturned tail in cobalt blue with a violet edge, tiny sun-yellow feet. Flat fills, crisp smooth edges, one subtle shade per shape at most. Full body, centered, generous margin. No text, no props.

### B3: `concept-b3.webp` (google/gemini-3-pro-image)
> Redesign the magpie mascot in image 1, keeping its bean-shaped plump body, flat no-outline minimalist kawaii style, big white tummy, cobalt blue (#3557d6) wing with violet (#7d5ce8) tip, upturned cobalt-violet tail, small grey feet and plain pale lilac background (#f4f0f8). Changes: the head, back and face are soft black (#16161d). A short, slightly hooked dark grey beak juts out from the front of the head, extending past the body outline (the silhouette shows the beak). The eyes are white circles with a large black pupil dot each, placed on the black face so they pop. Pink blush ovals (#f7aaa0) under the eyes. Keep it extremely simple, cheerful and adorable. Full body, three-quarter view, centered, generous margin. No text, no props.

### B4: `concept-b4.webp` (google/gemini-3-pro-image)
> Variation of the magpie mascot in image 1 in the same flat, no-outline minimalist kawaii style on a plain pale lilac background (#f4f0f8). Make it a smooth teardrop body leaning slightly forward with the head facing right in profile-ish three-quarter view: the soft black (#16161d) head has a neat little black-grey beak poking out of its silhouette to the right. One large white eye with a black pupil dot and tiny highlight is clearly visible, the far eye just peeking. Pink cheek (#f7aaa0). White (#fffdfa) belly sweeping up to the chest, white shoulder patch, short rounded cobalt blue (#3557d6) wing with violet (#7d5ce8) tip, a long elegant tail angled up behind, cobalt fading to violet, two tiny grey feet. Bright, colourful, adorable, very few shapes, crisp edges. Full body, centered, generous margin. No text, no props.

## Round 3: more bird-like, three colours, ruffled (inspired by `concepts/ref.webp`)

The brief changed after review:
- only black, white and dark blue;
- slightly ruffled feathers;
- more bird-like and less chibi.

`ref.webp` is the user's reference: a flying cartoon magpie carrying a job card.

Palette: black `#141419`, white `#fffdfa`, dark blue `#22388f` with a `#2f4fb3` sheen.

### C1: `concept-c1.webp` (google/gemini-3-pro-image)
> Original mascot character design: a cute but bird-like magpie, standing, three-quarter view facing right, full body. Proportions of a real magpie simplified for a mascot: rounded chest, a distinct head with a short stout black beak clearly protruding out of the head silhouette, a long straight graduated tail behind. Strict three-colour palette ONLY: soft black (#141419), warm white (#fffdfa) and deep iridescent dark blue (#22388f) with slightly lighter dark-blue highlights (#2f4fb3). No other colours: no pink, no yellow, no grey feet (feet are black). Black head, breast and back; white belly and flanks; a white shoulder (scapular) patch; wings and tail in dark blue sheen with black edges. The feathers are slightly ruffled: a few soft tufts on the crown and nape, small jagged feather edges on the chest boundary and wing tips, a fluffy cheek tuft — but still clean shapes. The eye is a round white eye with a black pupil dot and tiny highlight, friendly and curious, beak slightly open in a smile. Clean flat cartoon illustration with gentle cel shading, crisp edges, no texture, no outline. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text, no props.

### C2: `concept-c2.webp` (google/gemini-3-pro-image, reference: `concept-b2.webp`)
> Make the magpie mascot in image 1 more bird-like and less chibi, keeping its friendly character and the beak that sticks out of the head outline. Smaller head relative to the body, a proper rounded chest, a slimmer body that tapers into a long, straight, graduated tail, thin black legs and feet. Use ONLY three colours: soft black (#141419), warm white (#fffdfa) and deep dark blue (#22388f) with a lighter dark-blue sheen (#2f4fb3). Remove the pink cheeks and the yellow: the beak and feet are black. Black head, chest and back; white belly; white shoulder patch; wing and tail are dark blue with black tips. Feathers slightly ruffled: a few soft spiky tufts on the crown and the back of the head, feathery jagged edge where black chest meets white belly, separated feather tips on the wing and tail. Eyes: white with a black pupil dot. Flat cartoon style with soft cel shading, crisp edges, no outlines, no texture. Three-quarter view, standing, full body, centered, plain pale lilac background (#f4f0f8). No text, no props.

### C3: `concept-c3.webp` (openai/gpt-image-2)
> Original mascot character: a charming cartoon magpie, more bird-like than chibi, perched and standing in side three-quarter view facing left, full body. Looks like a real Eurasian magpie simplified into bold flat shapes: rounded black head with a strong short black beak that protrudes clearly beyond the head, a round white eye with a black pupil and a small highlight, a plump black chest, white belly and a white wing-shoulder patch, folded wing in glossy deep dark blue (#22388f) with lighter blue sheen strokes (#2f4fb3) and black primaries, a long elegant graduated tail in dark blue fading to black, thin black legs. Feathers gently ruffled: soft tufts on the crown and nape, a feathery zig-zag border between the black chest and the white belly, slightly separated feather tips on wing and tail. STRICT palette: only black (#141419), white (#fffdfa) and dark blue (#22388f / #2f4fb3). No pink, no yellow, no grey. Friendly, curious, a little cheeky. Clean flat vector-like illustration, soft cel shading, no outline, no texture. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text, no props.

### C4: `concept-c4.webp` (openai/gpt-image-2)
> Original mascot character: a cute cartoon magpie with wings spread, mid-hop as if about to fly, three-quarter view facing right, full body. Bird-like proportions (not chibi): defined head, a short strong black beak open in a happy chirp and clearly sticking out of the head silhouette, a round white eye with a black pupil and highlight. Plump black chest, clean white belly, wings opened upward showing layered, slightly ruffled flight feathers: black with deep dark-blue iridescence (#22388f) and lighter blue sheen highlights (#2f4fb3), a white patch on each wing. Long graduated tail in dark blue with black edges, thin black legs tucked. Ruffled crown tuft and a fluffy feathery edge on the chest. STRICT palette: only black (#141419), white (#fffdfa) and dark blue (#22388f / #2f4fb3); no pink, no yellow, no grey. Clean flat vector-like cartoon with soft cel shading, crisp edges, no outline, no texture. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text, no props.

## Round 4: simplified C3, a geometric logo-like silhouette (reference image 1 = `concept-c3.webp`)

The brief changed after review: keep C3's look with far less detail, as a distinct, icon-like shape.

### D1: `concept-d1.webp` (openai/gpt-image-2)
> Simplify the magpie in image 1 into a bold, minimal mascot mark with a distinct, instantly readable silhouette, like a modern app-icon bird logo built from a few smooth geometric curves (circle arcs). Keep the pose: standing, side view facing left, long straight tail, short pointed beak sticking out of the head. Use only about 6 flat shapes in total: black head+chest+back as one shape, one white belly shape, one white shoulder patch, one dark blue (#22388f) wing shape, one dark blue tail wedge, black beak and two simple stick legs. Eye: a single white circle with a black pupil dot. No feather details, no tufts, no shading, no gradients, no outlines, no texture. Palette ONLY black (#141419), white (#fffdfa), dark blue (#22388f). Still friendly and charming. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text.

### D2: `concept-d2.webp` (openai/gpt-image-2)
> Turn the magpie in image 1 into an ultra-minimal geometric mascot: a rounded teardrop body that sweeps up into the head, a crisp triangular beak protruding to the left, one long tapered tail pointing down-right, built only from smooth arcs like a clean vector logo. Flat colours only, no shading, no feather lines, no outlines. Black (#141419) head and back, white (#fffdfa) belly as one clean curved shape, a small white shoulder flash, the wing as a single dark-blue (#22388f) leaf shape, the tail dark blue. The eye is a white dot with a smaller black pupil, giving a friendly look. Tiny simple black legs. Strictly three colours: black, white, dark blue. Distinct, iconic silhouette that still reads at 24 pixels. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text.

### D3: `concept-d3.webp` (openai/gpt-image-2)
> Redraw the magpie in image 1 as a minimal, friendly brand mascot with much less detail: a plump, simple bird built from bold smooth shapes, facing left, slight upward head tilt as if curious, short beak sticking out. The silhouette must be distinct: round head, round chest, long straight tail held at a slight upward angle. Flat fills only (no shading, no feathers drawn, no outline): black (#141419) head, chest and back; white (#fffdfa) belly; a white crescent on the shoulder; a dark blue (#22388f) wing drawn as one simple rounded shape; a dark blue tail. One round white eye with a black pupil. Two thin black legs with simple three-toed feet. Only black, white and dark blue. Charming, clean, iconic, like a flat app logo bird but fully a magpie. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text.

### D4: `concept-d4.webp` (google/gemini-3-pro-image)
> Simplify the magpie in image 1 into a flat, minimal vector mascot logo with very few shapes and a distinctive silhouette, composed from smooth circular arcs like a modern geometric bird icon. Side view facing left, standing, long tail. Shapes: black (#141419) head-and-back shape, white (#fffdfa) belly shape, white shoulder patch, single dark-blue (#22388f) wing shape, dark blue tail, small black pointed beak protruding from the head, simple black stick legs. The eye is a white circle with a black pupil dot. Absolutely no feather texture, no tufts, no shading, no gradients, no outlines. Only black, white and dark blue. Friendly and cute but bird-like, not chibi. Plain flat pale lilac background (#f4f0f8). Centered, generous margin. No text.

## Chosen design: D1

The user picked `concept-d1.webp`. Its lossless original is `source/magpie-master.png`, and `tools/cut_parts.py` cuts every rig part out of that one image by colour region. No per-part generations were needed, so all the parts are pixel-consistent with the approved art. Expression parts are drawn procedurally in the same flat style: the happy-eye arc and the split beak.

### Props: `source/props-sheet.png` (openai/gpt-image-2, reference image 1 = `concept-d1.webp`)
> A prop sheet for the magpie mascot in image 1, drawn in exactly the same ultra-minimal flat geometric style (smooth arcs, flat fills, no outlines, no shading, no texture). Four separate small icons arranged in a 2x2 grid with lots of empty space between them, each icon fully inside its quarter, nothing touching: top-left: a sheet of paper (white #fffdf9 rectangle with gently rounded corners and a folded top-right corner) with three short horizontal dark blue (#12338e) rounded lines on it; top-right: a closed envelope (white #fffdf9 rounded rectangle) with a dark blue (#12338e) V-shaped flap line; bottom-left: a single teardrop-shaped sweat drop in light periwinkle blue (#8fa8ff) with a small white highlight; bottom-right: a four-pointed sparkle star with concave sides in warm sun yellow (#f6b829). The background is a solid, perfectly uniform pure chroma green (#00ff00) everywhere. No magpie, no text, no shadows.

### Props: `source/sunbed.png` (openai/gpt-image-2, no reference image)
For the `weekend` mood. Two variants were generated; the second was chosen because its blue frame reads on the pale stage disc, where a white frame fades. `cut_parts.py` keys it, flips it so the backrest sits behind the left-facing setup bird, and the animation mirrors bird and bed together to face right.
> A single prop icon for a minimal mascot: a wooden-frame beach deck lounger seen in pure side profile, built from a few bold geometric shapes like a modern flat app icon (no outlines, no shading, no texture, no gradients). Long low seat, backrest raised at the LEFT end at about 40 degrees, two short stubby legs. Fabric of seat and backrest: warm white (#fffdf9) with bold dark blue (#12338e) stripes across it; frame and legs: dark blue (#12338e). Only these two colours. The background is a solid, perfectly uniform pure chroma green (#00ff00) everywhere. Centered, wide composition, generous margin, nothing touching the edges. No bird, no people, no umbrella, no sand, no text, no shadows.

## Setup wizard scenes (`source/scenes/`)

There is one still scene per step of the setup wizard. Each was generated with `openai/gpt-image-2` (1:1, 1K). Reference image 1 is `source/magpie-master.png`, downscaled to 320px. `tools/cut_scenes.py` keys the chroma green, re-fills every pixel with the nearest palette colour and writes `frontend/src/onboarding/art/*.webp`.

All four prompts share this text, with only the **New detail** sentence changing:

> Redraw the magpie mascot from image 1 in exactly the same ultra-minimal flat geometric style (smooth circle arcs, flat fills, no outlines, no shading, no gradients, no glow, no lighting effects, no texture). Keep its exact shapes: one black (#16161a) head+chest+back shape, white (#fffdf9) belly, small white shoulder flash, one dark blue (#12338e) leaf-shaped wing, dark blue tail wedge, short pointed black beak sticking out of the round head, a round white eye with a black pupil, two thin black stick legs. Side view, standing, facing left. New detail: … Only these colours. The background is a solid, perfectly uniform pure chroma green (#00ff00) everywhere, flat, edge to edge. Full body, centered, generous margin, nothing touching the edges. No ground, no shadow, no text.

- **`password.png`**: "the magpie holds a small old-fashioned key in its beak, flat sun yellow (#f6b829): a round bow with a hole, a short shaft and two square teeth, in the same flat geometric style."
- **`cv.png`**: "the magpie carries a single sheet of paper in its beak, held by the top corner so the page hangs down in front of its chest: a white (#fffdf9) rectangle with gently rounded corners and a folded top-right corner, with three short horizontal dark blue (#12338e) rounded lines on it, in the same flat geometric style."
- **`details.png`**: "a name badge card stands upright on the ground in front of the magpie, to its left, about as tall as the bird's belly, and the bird looks at it proudly: a white (#fffdf9) rounded rectangle card in landscape orientation with a small sun yellow (#f6b829) clip tab on top, on the card a dark blue (#12338e) circle avatar on the left and two short horizontal dark blue rounded lines on the right, in the same flat geometric style."
- **`career.png`**: "the magpie stands on top of a neat low stack of three sheets of paper lying flat and slightly offset like steps, and looks down at them, checking them: each sheet is a white (#fffdf9) flat slab seen from the side with gently rounded corners and a thin dark blue (#12338e) edge stripe, the stack about as tall as the bird's legs, in the same flat geometric style."

A first try with `openai/gpt-image-2.6-sunburst` ignored the chroma-green background and added a glow, so it wasn't used.

## Golden-hour (marketing) reference set (`realistic/`)

Generated on 2026-12-08 with the prompt kit in `mascot-realistic-brand-guide.md` §8 and committed unedited. Each prompt is the kit's four parts verbatim: the reference line, the three-paragraph master style block, one scene, and the avoid list.

- **Image 1** is `source/magpie-master.png`.
- **Image 2** is `realistic/realistic-hero-flight-16x9.webp`, pinned to commit `3263ec4`.
- Both are passed as raw GitHub URLs.

| File | Model | Aspect / size | References | Scene |
|---|---|---|---|---|
| `realistic-hero-flight-16x9.webp` | google/gemini-3-pro-image | 16:9, 2K | image 1 only (the reference line without its image-2 sentence) | Hero, flight with a job (hero run 4 below) |
| `realistic-perched-cv-4x3.webp` | google/gemini-3-pro-image | 4:3, 2K | images 1 and 2 | Perched with a CV |
| `realistic-night-key-4x3.webp` | google/gemini-3-pro-image | 4:3, 2K | images 1 and 2 | The key, night variant (before "kept smaller and cooler than the sun" was added) |
| `realistic-spot-portrait-1x1.webp` | openai/gpt-image-2 | 1:1, 1024 | images 1 and 2 | Spot portrait |

### How the kit got here

**First guide: a "detailed, painterly" bird.** It asked for a hand-painted animated-film background with a cel-shaded character, layered feathers and bird-like proportions.

- The first hero came out pastel, with a grey belly.
- After adding the value-structure sentence it matched the mock-up's light, but the bird read as a **realistic** magpie: natural proportions, feather detail, a nature-illustration feel.

The user rejected that set. What they wanted from the mock-up was a whimsical, expressive bird with flatter colours, between a cartoon and a painting, in a painted art direction close to stylized team-based game art. None of those images were kept.

**Second guide: the "stylized painted" bird.** Four hero runs, none of them kept except the last:

1. **Right style, wrong details.** The new style paragraph was plump, cartoony and "flat colour blocks with soft painted gradient shading". It got the style, but the head turned back against the direction of flight and the wings came out pale pastel blue.
2. **Too flat.** The run added "deep saturated cobalt … never pale" and "facing right". It swung to flat vector clip-art: thick orange rims, a busy pine pattern, a smaller eye.
3. **The right balance, wrong silhouette.** The style paragraph was rewritten as "halfway between a flat cartoon and a painting … every shape painted with soft gradient shading that gives it round volume". That got the balance, but the bird was a ball with tucked wings and the find was a scroll.
4. **Accepted.** This run added "clearly a bird shape and not a ball", "both wings spread wide and raised high" and "one flat sheet (not a scroll)".

With the accepted hero as image 2, the perched CV, night key and portrait scenes each landed on the first run.
