# Sign-in and setup wizard: light (Sunrise) art

Model: Nano Banana 3 (`google/gemini-nano-banana-3` on OpenRouter), 9:16 at 2K. Each layer was
painted from the wizard's dark layer as image 1, with the landing page's light scene as image 2
for the palette. The middle and foreground layers went in on a flat pale lilac ground
(`#D6D6EE`), which `tools/build_light.py` keys out.

Shared style line, appended to the first three prompts:

> Match the light, palette and mood of image 2: a bright, misty spring morning, soft lilac-blue
> sky, warm pale-yellow sun, fresh greens, soft lavender shadows, painterly storybook
> illustration style with clean shapes, the same brush style as image 1.

## Sky (`bg_0`)

> Repaint image 1 as a bright early morning instead of dusk. Keep the exact same composition,
> framing and every shape in place: the sun disc in the same position and size, the same
> mountains, pine-covered ridges, hills and valley mist. Make the sky a light lilac-blue with a
> warm pale-yellow sun and soft white clouds, the ridges in airy light blue-violet and soft sage
> tones fading into bright morning mist. *(style line)* No text, no birds, no people.

## Shared ground, the flying magpie (`bg_1_1`)

> Repaint image 1 in bright morning daylight. Keep the exact same composition, framing, shapes
> and positions of everything: the rocky clearing, every rock and the magpie flying with the
> parcel. Keep the flat pale lilac background exactly as it is, a perfectly flat untextured
> colour, nothing painted on it. The ground becomes warm sunlit earth with fresh green grass
> tufts and moss, rocks in light warm grey with soft lavender shadows. The magpie keeps its exact
> design, pose and colours (black, white, glossy blue wings). *(style line)*

## Foreground foliage (`bg_2`)

> Repaint image 1 in bright morning daylight. Keep the exact same composition and silhouettes:
> the tree trunk and leafy branch at the top left and the leafy plants at the bottom corners,
> every leaf in the same place and size. Keep the flat pale lilac background exactly as it is, a
> perfectly flat untextured colour, nothing painted on it. The foliage becomes fresh sunlit
> greens with lighter edges and soft shading, the tree trunk warm brown bark. *(style line)*

## The other scenes (`bg_1_0`, `bg_1_2`, `bg_1_3`, `bg_1_login`)

Edits of the light `bg_1_1` (image 1), with the dark scene as image 2, so the ground stays the same:

> Edit image 1: remove the flying magpie and its parcel completely. Then add the scene of image 2
> at exactly the same position and size as in image 2: *(the scene)*. Keep the ground, every
> rock, grass tuft, the framing and the flat pale lilac background of image 1 exactly as they
> are; the background must stay a perfectly flat untextured colour with nothing painted on it.
> Light the new objects with image 1's bright, soft morning sunlight and lavender shadows, in the
> same painterly storybook style. The magpie keeps its exact design and colours from image 2
> (black head, white belly, glossy blue wings, dark eye). *(material line)*

| Layer | Scene | Material line |
|---|---|---|
| `bg_1_0` | the small steel safe standing on the ground with the magpie perched on top of it | The safe becomes a warm steel-grey with sunlit highlights. |
| `bg_1_2` | the vintage typewriter on the ground with a sheet of paper in it and the magpie sitting at it typing | The typewriter becomes a warm dark charcoal-brown with sunlit brass details. |
| `bg_1_3` | as `bg_1_2`, and the stacks of paper on both sides | …and the paper stacks warm cream. |
| `bg_1_login` | the small steel safe with the magpie on top of it, wings spread, holding a shiny gold coin in its beak | The safe becomes a warm steel-grey with sunlit highlights, the coin bright gold. |
