import { parseAtlas, parseSkeleton, type Animation, type SkeletonData } from './data.ts'
import {
  applyAnimation,
  copyPose,
  mixPoses,
  setupPose,
  worldTransforms,
  type Pose,
} from './pose.ts'

/**
 * A tiny Canvas2D player for one Spine skeleton: track 0 plays a looping
 * animation (crossfading on change) or a one-shot that reports completion;
 * track 1 layers an overlay loop (the blink) on top. Every player shares one
 * requestAnimationFrame loop, and players that are scrolled out of view or
 * paused are skipped.
 */

export type Rig = { data: SkeletonData; image: HTMLImageElement }

const rigs = new Map<string, Promise<Rig>>()

/** Load (once) and parse a rig. The atlas image is decoded before it resolves. */
export function loadRig(jsonText: string, atlasText: string, imageUrl: string): Promise<Rig> {
  let rig = rigs.get(imageUrl)
  if (!rig) {
    const data = parseSkeleton(JSON.parse(jsonText), parseAtlas(atlasText))
    const image = new Image()
    image.src = imageUrl
    rig = image.decode().then(() => ({ data, image }))
    rigs.set(imageUrl, rig)
  }
  return rig
}

// ---------------------------------------------------------------- shared ticker
type Tickable = { tick(dt: number): void }
const active = new Set<Tickable>()
let raf = 0
let last = 0

function frame(now: number) {
  const dt = last ? Math.min(0.1, (now - last) / 1000) : 0
  last = now
  for (const p of active) p.tick(dt)
  raf = active.size ? requestAnimationFrame(frame) : 0
  if (!raf) last = 0
}

function start(p: Tickable) {
  active.add(p)
  if (!raf) raf = requestAnimationFrame(frame)
}

function stop(p: Tickable) {
  active.delete(p)
}

// ---------------------------------------------------------------- player
type Track = { anim: Animation; time: number; loop: boolean }

export type PlayerOptions = {
  /** Crossfade between track 0 animations, in seconds. */
  mix?: number
  /** Draw a single still frame and never tick. */
  still?: boolean
}

export class SpinePlayer implements Tickable {
  private readonly canvas: HTMLCanvasElement
  private readonly ctx: CanvasRenderingContext2D
  private readonly data: SkeletonData
  private readonly image: HTMLImageElement
  private readonly mixDuration: number
  private readonly still: boolean
  private readonly setup: Pose
  private readonly from: Pose
  private readonly to: Pose
  private readonly pose: Pose
  private readonly world: Float32Array
  private current: Track | null = null
  private previous: Track | null = null
  private mixTime = 0
  private overlay: Track | null = null
  private onComplete: (() => void) | null = null
  private visible = true
  private observer: IntersectionObserver | null = null
  private cssSize = 0

  constructor(canvas: HTMLCanvasElement, rig: Rig, options: PlayerOptions = {}) {
    this.canvas = canvas
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('magpie: no 2D canvas context')
    this.ctx = ctx
    this.data = rig.data
    this.image = rig.image
    this.mixDuration = options.mix ?? 0.25
    this.still = options.still ?? false
    this.setup = setupPose(this.data)
    this.from = setupPose(this.data)
    this.to = setupPose(this.data)
    this.pose = setupPose(this.data)
    this.world = new Float32Array(this.data.bones.length * 6)
    // Browsers may evict a 2D canvas's pixels (e.g. in a background tab): repaint a still.
    canvas.addEventListener('contextrestored', this.redraw)
    if (!this.still && typeof IntersectionObserver !== 'undefined') {
      this.observer = new IntersectionObserver((entries) => {
        this.visible = entries.some((e) => e.isIntersecting)
        if (this.visible) start(this)
        else stop(this)
      })
      this.observer.observe(canvas)
    }
  }

  /** Match the canvas backing store to its CSS size and the screen's pixel ratio. */
  resize(cssSize: number): void {
    this.cssSize = cssSize
    const dpr = Math.min(3, window.devicePixelRatio || 1)
    const px = Math.round(cssSize * dpr)
    if (this.canvas.width !== px) this.canvas.width = px
    if (this.canvas.height !== px) this.canvas.height = px
    this.draw()
  }

  /**
   * Play an animation on track 0. Loops crossfade from whatever is playing; a
   * one-shot calls `onComplete` when it ends. `at` starts it part-way (seconds).
   */
  play(name: string, { loop = true, at = 0, onComplete }: { loop?: boolean; at?: number; onComplete?: () => void } = {}): void {
    const anim = this.data.animations[name]
    if (!anim) throw new Error(`magpie: no animation ${name}`)
    if (this.current?.anim === anim && this.current.loop === loop && !onComplete) return
    this.previous = this.current && !this.still ? this.current : null
    this.mixTime = 0
    this.current = { anim, time: at, loop }
    this.onComplete = onComplete ?? null
    if (this.still) this.draw()
    else if (this.visible) start(this)
  }

  /** Layer a looping overlay (e.g. blink) on top of track 0, or clear it. */
  setOverlay(name: string | null): void {
    if (this.still) return
    if (!name) {
      this.overlay = null
      return
    }
    const anim = this.data.animations[name]
    if (!anim) throw new Error(`magpie: no animation ${name}`)
    if (this.overlay?.anim !== anim) this.overlay = { anim, time: 0, loop: true }
  }

  private readonly redraw = () => this.draw()

  dispose(): void {
    stop(this)
    this.canvas.removeEventListener('contextrestored', this.redraw)
    this.observer?.disconnect()
    this.observer = null
  }

  tick(dt: number): void {
    const cur = this.current
    if (cur) {
      cur.time += dt
      if (!cur.loop && cur.time >= cur.anim.duration) {
        cur.time = cur.anim.duration
        const done = this.onComplete
        this.onComplete = null
        done?.()
      }
    }
    if (this.previous) {
      this.previous.time += dt
      this.mixTime += dt
      if (this.mixTime >= this.mixDuration) this.previous = null
    }
    if (this.overlay) this.overlay.time += dt
    this.draw()
  }

  private sampleTime(t: Track): number {
    if (!t.loop || t.anim.duration <= 0) return Math.min(t.time, t.anim.duration)
    return t.time % t.anim.duration
  }

  private draw(): void {
    if (!this.cssSize) return
    const { data, pose } = this
    copyPose(this.setup, this.to)
    if (this.current) applyAnimation(data, this.current.anim, this.sampleTime(this.current), this.to)
    if (this.previous) {
      copyPose(this.setup, this.from)
      applyAnimation(data, this.previous.anim, this.sampleTime(this.previous), this.from)
      mixPoses(this.from, this.to, this.mixTime / this.mixDuration, pose)
    } else {
      copyPose(this.to, pose)
    }
    if (this.overlay) applyAnimation(data, this.overlay.anim, this.sampleTime(this.overlay), pose)
    worldTransforms(data, pose, this.world)
    this.render()
  }

  private render(): void {
    const { ctx, canvas, data, pose, world, image } = this
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    // Fit the rig's fixed frame into the canvas, centred, y up.
    const f = data.frame
    const k = Math.min(canvas.width / f.width, canvas.height / f.height)
    const ox = (canvas.width - f.width * k) / 2 - f.x * k
    const oy = (canvas.height - f.height * k) / 2 + (f.y + f.height) * k
    ctx.imageSmoothingQuality = 'high'
    for (let s = 0; s < data.slots.length; s++) {
      const name = pose.attachments[s]
      const alpha = pose.alpha[s]
      if (!name || alpha <= 0) continue
      const slot = data.slots[s]
      const att = slot.attachments[name]
      if (!att) continue
      const w = slot.bone * 6
      // Bone world matrix.
      const [ba, bb, bc, bd, bx, by] = [world[w], world[w + 1], world[w + 2], world[w + 3], world[w + 4], world[w + 5]]
      // Attachment local: offset, rotation, scale.
      const r = (att.rotation * Math.PI) / 180
      const aa = Math.cos(r) * att.scaleX
      const ab = -Math.sin(r) * att.scaleY
      const ac = Math.sin(r) * att.scaleX
      const ad = Math.cos(r) * att.scaleY
      // bone * attachment
      const ma = ba * aa + bb * ac
      const mb = ba * ab + bb * ad
      const mc = bc * aa + bd * ac
      const md = bc * ab + bd * ad
      const mx = ba * att.x + bb * att.y + bx
      const my = bc * att.x + bd * att.y + by
      // view (scale k, flip y) * m * flip-y for the y-down image.
      ctx.setTransform(k * ma, -k * mc, -k * mb, k * md, ox + k * mx, oy - k * my)
      ctx.globalAlpha = alpha
      const { region } = att
      ctx.drawImage(image, region.x, region.y, region.w, region.h, -att.width / 2, -att.height / 2, att.width, att.height)
    }
    ctx.globalAlpha = 1
  }
}
