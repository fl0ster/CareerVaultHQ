import { type CSSProperties, useEffect, useRef } from 'react'
import layer0 from './art/parallax/layer-0.webp'
import layer1 from './art/parallax/layer-1.webp'
import layer2 from './art/parallax/layer-2.webp'
import layer3 from './art/parallax/layer-3.webp'
import layer4 from './art/parallax/layer-4.webp'
import layer5 from './art/parallax/layer-5.webp'

/**
 * The account step's scene: the magpie on its safe in the misty forest, in six layers from the
 * sky to the leaves in front. Each layer fades in once it and every layer behind it has loaded,
 * back to front. The layers drift with the cursor, or with the tilt of a phone, the nearer ones
 * further, by at most `depth` pixels.
 */
const LAYERS = [
  { src: layer0, depth: 4 },
  { src: layer1, depth: 8 },
  { src: layer2, depth: 13 },
  { src: layer3, depth: 18 },
  { src: layer4, depth: 20 },
  { src: layer5, depth: 30 },
]

/** Gap between one layer fading in and the next, ms */
const STAGGER = 180
/** Tilt from the resting angle that moves the layers all the way, degrees */
const TILT_RANGE = 18
/** Share of the way to the target covered each frame: the easing of the drift */
const FOLLOW = 0.06

type OrientationEventWithPermission = typeof DeviceOrientationEvent & {
  requestPermission?: () => Promise<'granted' | 'denied'>
}

const clamp = (v: number) => Math.max(-1, Math.min(1, v))

export default function ParallaxScene() {
  const scene = useRef<HTMLDivElement>(null)

  // Fade the layers in back to front, each only once it has loaded and decoded.
  useEffect(() => {
    const imgs = [...(scene.current?.querySelectorAll('img') ?? [])]
    let cancelled = false
    void (async () => {
      for (const img of imgs) {
        await img.decode().catch(() => {}) // a broken layer is skipped, not waited on forever
        if (cancelled) return
        img.classList.add('on')
        await new Promise((r) => setTimeout(r, STAGGER))
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  // The drift: pointer on desktop, device tilt on phones, eased towards in a frame loop that
  // stops once the layers have caught up.
  useEffect(() => {
    const el = scene.current
    if (!el || matchMedia('(prefers-reduced-motion: reduce)').matches) return

    const target = { x: 0, y: 0 }
    const now = { x: 0, y: 0 }
    let frame = 0
    const tick = () => {
      now.x += (target.x - now.x) * FOLLOW
      now.y += (target.y - now.y) * FOLLOW
      el.style.setProperty('--mx', now.x.toFixed(4))
      el.style.setProperty('--my', now.y.toFixed(4))
      const settled = Math.abs(target.x - now.x) < 0.001 && Math.abs(target.y - now.y) < 0.001
      frame = settled ? 0 : requestAnimationFrame(tick)
    }
    const aim = (x: number, y: number) => {
      target.x = clamp(x)
      target.y = clamp(y)
      if (!frame) frame = requestAnimationFrame(tick)
    }

    const onPointer = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      aim((e.clientX / innerWidth) * 2 - 1, (e.clientY / innerHeight) * 2 - 1)
    }
    const onLeave = () => aim(0, 0)

    // Tilt is measured from how the phone was held when the first reading came in.
    let rest: { beta: number; gamma: number } | null = null
    const onTilt = (e: DeviceOrientationEvent) => {
      if (e.beta == null || e.gamma == null) return
      rest ??= { beta: e.beta, gamma: e.gamma }
      aim((e.gamma - rest.gamma) / TILT_RANGE, (e.beta - rest.beta) / TILT_RANGE)
    }

    // Android sends the tilt unasked. iOS sends it only once asked, and may ask only from a tap:
    // the first one will do.
    addEventListener('deviceorientation', onTilt)
    const Orientation = window.DeviceOrientationEvent as OrientationEventWithPermission | undefined
    const askForTilt = () => void Orientation?.requestPermission?.().catch(() => {})
    if (Orientation?.requestPermission) addEventListener('touchend', askForTilt, { once: true })

    addEventListener('pointermove', onPointer)
    document.documentElement.addEventListener('pointerleave', onLeave)
    return () => {
      cancelAnimationFrame(frame)
      removeEventListener('pointermove', onPointer)
      document.documentElement.removeEventListener('pointerleave', onLeave)
      removeEventListener('deviceorientation', onTilt)
      removeEventListener('touchend', askForTilt)
    }
  }, [])

  return (
    <div className="parallax" ref={scene} aria-hidden="true">
      {LAYERS.map((l, i) => (
        <img
          key={i}
          src={l.src}
          alt=""
          decoding="async"
          style={{ '--depth': l.depth } as CSSProperties}
        />
      ))}
    </div>
  )
}
