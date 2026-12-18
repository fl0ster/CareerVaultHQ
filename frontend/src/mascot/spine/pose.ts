import type { Animation, Curve, Key, SkeletonData } from './data.ts'

/** A full pose: every bone's local transform plus every slot's attachment and alpha. */
export type Pose = {
  /** Per bone: x, y, rotation (deg), scaleX, scaleY. */
  bones: Float32Array
  attachments: (string | null)[]
  alpha: Float32Array
}

const B = 5 // floats per bone in Pose.bones

export function setupPose(data: SkeletonData): Pose {
  const bones = new Float32Array(data.bones.length * B)
  data.bones.forEach((b, i) => {
    bones.set([b.x, b.y, b.rotation, b.scaleX, b.scaleY], i * B)
  })
  return {
    bones,
    attachments: data.slots.map((s) => s.attachment),
    alpha: Float32Array.from(data.slots.map((s) => s.color[3])),
  }
}

export function copyPose(from: Pose, to: Pose): void {
  to.bones.set(from.bones)
  for (let i = 0; i < from.attachments.length; i++) to.attachments[i] = from.attachments[i]
  to.alpha.set(from.alpha)
}

/** Solve a cubic bezier segment for the value at time t. */
function bezier(t: number, t0: number, v0: number, t1: number, v1: number, c: number[], at: number) {
  const [cx1, cy1, cx2, cy2] = [c[at], c[at + 1], c[at + 2], c[at + 3]]
  const x = (s: number) => {
    const u = 1 - s
    return u * u * u * t0 + 3 * u * u * s * cx1 + 3 * u * s * s * cx2 + s * s * s * t1
  }
  let lo = 0
  let hi = 1
  for (let i = 0; i < 18; i++) {
    const mid = (lo + hi) / 2
    if (x(mid) < t) lo = mid
    else hi = mid
  }
  const s = (lo + hi) / 2
  const u = 1 - s
  return u * u * u * v0 + 3 * u * u * s * cy1 + 3 * u * s * s * cy2 + s * s * s * v1
}

function interpolate(curve: Curve, t: number, a: Key, b: Key, i: number): number {
  const v0 = a.values[i]
  const v1 = b.values[i]
  if (curve === 'stepped') return v0
  if (curve === 'linear') return v0 + ((v1 - v0) * (t - a.time)) / (b.time - a.time)
  return bezier(t, a.time, v0, b.time, v1, curve, i * 4)
}

/** Values of a keyed timeline at time t, written into out. */
function sample(keys: Key[], t: number, out: number[]): void {
  const n = keys[0].values.length
  if (t <= keys[0].time || keys.length === 1) {
    for (let i = 0; i < n; i++) out[i] = keys[0].values[i]
    return
  }
  const last = keys[keys.length - 1]
  if (t >= last.time) {
    for (let i = 0; i < n; i++) out[i] = last.values[i]
    return
  }
  let k = 0
  while (keys[k + 1].time <= t) k++
  for (let i = 0; i < n; i++) out[i] = interpolate(keys[k].curve, t, keys[k], keys[k + 1], i)
}

const tmp = [0, 0, 0, 0]

/**
 * Apply an animation at time t over `pose`, which must hold the setup pose (or
 * a lower track's result). Values are absolute, Spine style: rotate and
 * translate add to the setup pose, scale multiplies it.
 */
export function applyAnimation(data: SkeletonData, anim: Animation, t: number, pose: Pose): void {
  for (const tl of anim.bones) {
    const setup = data.bones[tl.bone]
    const o = tl.bone * B
    sample(tl.keys, t, tmp)
    if (tl.prop === 'rotate') {
      pose.bones[o + 2] = setup.rotation + tmp[0]
    } else if (tl.prop === 'translate') {
      pose.bones[o] = setup.x + tmp[0]
      pose.bones[o + 1] = setup.y + tmp[1]
    } else {
      pose.bones[o + 3] = setup.scaleX * tmp[0]
      pose.bones[o + 4] = setup.scaleY * tmp[1]
    }
  }
  for (const tl of anim.attachments) {
    let name = tl.keys[0].name
    for (const k of tl.keys) {
      if (k.time <= t) name = k.name
      else break
    }
    pose.attachments[tl.slot] = name
  }
  for (const tl of anim.colors) {
    sample(tl.keys, t, tmp)
    pose.alpha[tl.slot] = tmp[3]
  }
}

/** Crossfade: out = a + (b - a) * alpha. Attachments switch at the midpoint. */
export function mixPoses(a: Pose, b: Pose, alpha: number, out: Pose): void {
  for (let i = 0; i < out.bones.length; i++) out.bones[i] = a.bones[i] + (b.bones[i] - a.bones[i]) * alpha
  for (let i = 0; i < out.alpha.length; i++) out.alpha[i] = a.alpha[i] + (b.alpha[i] - a.alpha[i]) * alpha
  for (let i = 0; i < out.attachments.length; i++) {
    out.attachments[i] = alpha < 0.5 ? a.attachments[i] : b.attachments[i]
  }
}

/** World matrices [a, b, c, d, x, y] per bone (x' = a*x + b*y + tx, y' = c*x + d*y + ty). */
export function worldTransforms(data: SkeletonData, pose: Pose, out: Float32Array): void {
  for (let i = 0; i < data.bones.length; i++) {
    const o = i * B
    const r = (pose.bones[o + 2] * Math.PI) / 180
    const cos = Math.cos(r)
    const sin = Math.sin(r)
    const sx = pose.bones[o + 3]
    const sy = pose.bones[o + 4]
    const la = cos * sx
    const lb = -sin * sy
    const lc = sin * sx
    const ld = cos * sy
    const lx = pose.bones[o]
    const ly = pose.bones[o + 1]
    const w = i * 6
    const p = data.bones[i].parent
    if (p < 0) {
      out.set([la, lb, lc, ld, lx, ly], w)
      continue
    }
    const q = p * 6
    const [pa, pb, pc, pd, px, py] = [out[q], out[q + 1], out[q + 2], out[q + 3], out[q + 4], out[q + 5]]
    out[w] = pa * la + pb * lc
    out[w + 1] = pa * lb + pb * ld
    out[w + 2] = pc * la + pd * lc
    out[w + 3] = pc * lb + pd * ld
    out[w + 4] = pa * lx + pb * ly + px
    out[w + 5] = pc * lx + pd * ly + py
  }
}
