/**
 * The profile card's glow: the two or three colours a profile picture is made of, recast to sit
 * in the Pica palette. Only the hue and how vivid it is come from the picture; lightness is
 * fixed per theme, so the card's text keeps its contrast whatever the photo. A photo that cannot
 * be made to look good (grey, or confetti of every colour) gets no glow at all.
 */

/** One colour for each theme; set as `light-dark()` so the card follows the theme switch. */
export type Glow = string[]

type Peak = { h: number; c: number; w: number }

const SAMPLE = 40
const BINS = 24 // 15 degrees of hue each

/** sRGB (0-255) to OKLCH lightness, chroma and hue in degrees. */
function oklch(r: number, g: number, b: number) {
  const lin = (v: number) => {
    v /= 255
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  }
  const [R, G, B] = [lin(r), lin(g), lin(b)]
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B)
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B)
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B)
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
  const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
  const bb = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
  return { L, a, b: bb, c: Math.hypot(a, bb) }
}

const hueGap = (x: number, y: number) => {
  const d = Math.abs(x - y) % 360
  return d > 180 ? 360 - d : d
}

/** The picture's dominant vivid hues, strongest first; null when it has none worth showing. */
export function dominantHues(data: Uint8ClampedArray): Peak[] | null {
  const w = new Float64Array(BINS)
  const sa = new Float64Array(BINS)
  const sb = new Float64Array(BINS)
  const sc = new Float64Array(BINS)
  let pixels = 0
  let chromatic = 0
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 200) continue
    pixels++
    const p = oklch(data[i], data[i + 1], data[i + 2])
    // Deep shadows and blown highlights carry no colour worth keeping.
    if (p.c < 0.035 || p.L < 0.18 || p.L > 0.97) continue
    chromatic++
    const hue = (Math.atan2(p.b, p.a) * 180) / Math.PI
    const bin = Math.floor((((hue % 360) + 360) % 360) / (360 / BINS)) % BINS
    // Vivid pixels count for more: a red jumper should beat a beige wall of the same size.
    const weight = p.c
    w[bin] += weight
    sa[bin] += p.a * weight
    sb[bin] += p.b * weight
    sc[bin] += p.c * weight
  }
  // Almost all grey: a black-and-white photo, or a picture of a wall.
  if (!pixels || chromatic / pixels < 0.08) return null

  const total = w.reduce((s, v) => s + v, 0)
  // Each bin with its neighbours, so a hue split across a bin edge is not undercounted.
  const near = (i: number) => w[(i + BINS - 1) % BINS] + w[i] + w[(i + 1) % BINS]
  const order = [...w.keys()].sort((x, y) => near(y) - near(x))

  const peaks: Peak[] = []
  const taken = new Set<number>()
  for (const i of order) {
    if (peaks.length === 3) break
    if (taken.has(i)) continue
    let a = 0, b = 0, c = 0, n = 0
    for (const j of [(i + BINS - 1) % BINS, i, (i + 1) % BINS]) {
      a += sa[j]
      b += sb[j]
      c += sc[j]
      n += w[j]
    }
    if (!n) break
    const h = (((Math.atan2(b, a) * 180) / Math.PI) % 360 + 360) % 360
    const peak = { h, c: c / n, w: near(i) / total }
    // Too faint beside the main colour, or too close to a colour already picked.
    if (peaks.length && (peak.w < peaks[0].w * 0.2 || peaks.some((p) => hueGap(p.h, h) < 35))) continue
    peaks.push(peak)
    for (let k = -2; k <= 2; k++) taken.add((i + k + BINS) % BINS)
  }
  if (!peaks.length) return null

  // Confetti: colour spread over the whole wheel, with no few hues holding the picture together
  // (a rainbow, a noise pattern, a prank). Measured as the hue histogram's normalised entropy.
  const spread = -w.reduce((s, v) => (v ? s + (v / total) * Math.log(v / total) : s), 0) / Math.log(BINS)
  const held = peaks.reduce((s, p) => s + p.w, 0)
  if (spread > 0.85 || held < 0.5) return null

  // A loud second colour far round the wheel from the first (red against green) fights it on a
  // small card: keep the main colour's harmony and drop the loud one.
  return peaks.filter((p, i) => i === 0 || hueGap(p.h, peaks[0].h) < 110 || p.c < 0.17)
}

/**
 * Hues that turn sickly once pinned to the theme's lightness (pastel lime in the light theme,
 * olive and mud in the dark one) are turned to the nearest fresh neighbour, at most ~25 degrees.
 */
function nudge(h: number, dark: boolean) {
  const [from, to] = dark ? [72, 122] : [100, 122]
  if (h <= from || h >= to) return h
  return h - from < to - h ? from - 6 : to + 8
}

const fmt = (L: number, c: number, h: number, alpha = 1) =>
  `oklch(${L} ${c.toFixed(3)} ${h.toFixed(1)}${alpha < 1 ? ` / ${alpha}` : ''})`

/**
 * Each colour pinned to a lightness band for each theme. Light: L 0.90-0.95 under --text
 * (#4e4769) keeps >= 6:1. Dark: L 0.34-0.40 under --text (#c7c1e3) keeps >= 5:1. Chroma is
 * capped low so the glow tints the card without shouting over the feather blue and the sun.
 * In the dark theme the violet surface shows through, so warm hues blend in rather than go brown.
 */
export function glowFromHues(peaks: Peak[]): Glow {
  const light = [0.9, 0.93, 0.95]
  const dark = [0.37, 0.34, 0.4]
  // With fewer than three colours the main one fills the missing glows at another lightness.
  return [0, 1, 2].map((i) => {
    const p = peaks[i] ?? peaks[0]
    const lc = Math.min(p.c * 0.55, 0.065)
    const dc = Math.min(p.c * 0.6, 0.075)
    return `light-dark(${fmt(light[i], lc, nudge(p.h, false))}, ${fmt(dark[i], dc, nudge(p.h, true), 0.7)})`
  })
}

const cache = new Map<string, Promise<Glow | null>>()

/** The glow for a picture (a data URL or same-origin image); null when it should have none. */
export function photoGlow(src: string): Promise<Glow | null> {
  let glow = cache.get(src)
  if (!glow) {
    glow = (async () => {
      const img = new Image()
      img.src = src
      await img.decode()
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = SAMPLE
      const ctx = canvas.getContext('2d', { willReadFrequently: true })
      if (!ctx) return null
      // Centre-cropped like the avatar, so the colours are the ones the user sees.
      const side = Math.min(img.naturalWidth, img.naturalHeight)
      ctx.drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, SAMPLE, SAMPLE)
      const peaks = dominantHues(ctx.getImageData(0, 0, SAMPLE, SAMPLE).data)
      return peaks && glowFromHues(peaks)
    })().catch(() => null)
    cache.set(src, glow)
  }
  return glow
}
