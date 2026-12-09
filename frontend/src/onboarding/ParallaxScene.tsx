import { type CSSProperties, useEffect, useLayoutEffect, useRef, useState } from 'react'
import back from './art/parallax/bg_0.webp'
import scene0 from './art/parallax/bg_1_0.webp'
import scene1 from './art/parallax/bg_1_1.webp'
import scene2 from './art/parallax/bg_1_2.webp'
import scene3 from './art/parallax/bg_1_3.webp'
import sceneLogin from './art/parallax/bg_1_login.webp'
import front from './art/parallax/bg_2.webp'

/** The middle layer, one per wizard step (STEPS order), then the sign-in screen's. */
const SCENES = [scene0, scene1, scene2, scene3, sceneLogin]

/** The sign-in screen's scene: last, after the wizard steps. */
export const SIGN_IN_SCENE = SCENES.length - 1

/**
 * Every layer, decoded once per page load. The scene only shows when all of them are ready, so
 * nothing pops in layer by layer and later steps crossfade without waiting on the network.
 */
let loaded = false
let loading: Promise<void> | null = null
function loadLayers() {
  loading ??= Promise.allSettled(
    [back, ...SCENES, front].map((src) => {
      const img = new Image()
      img.src = src
      return img.decode()
    }),
  ).then(() => {
    loaded = true
  })
  return loading
}

/**
 * Where the drift is and which scene shows, kept across mounts: creating the account swaps the
 * whole wizard frame, and the new one carries on from here instead of jumping back.
 */
const drift = { x: 0, y: 0 }
let lastScene = -1

/** Degrees of device tilt that reach the edge of the movement. */
const TILT_RANGE = 20

/** A layer's share of the movement: the sky barely moves, the foliage most. */
const depth = (d: number) => ({ '--depth': d }) as CSSProperties

const clamp = (v: number) => Math.max(-1, Math.min(1, v))

/**
 * The setup wizard's art panel: a sky, the step's magpie scene and foreground foliage, each
 * drifting a little with the cursor (or the phone's tilt where that needs no permission prompt).
 */
export default function ParallaxScene({ step }: { step: number }) {
  const [ready, setReady] = useState(loaded)
  const [scene, setScene] = useState(lastScene < 0 ? step : lastScene)
  const root = useRef<HTMLDivElement>(null)

  // A new step (or a new frame on a later step) crossfades from the scene that was showing.
  useEffect(() => {
    lastScene = step
    // Two frames: the previous scene has to be drawn once for the fade to run from it.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => setScene(step))
    })
    return () => cancelAnimationFrame(frame)
  }, [step])

  useLayoutEffect(() => {
    root.current?.style.setProperty('--px', drift.x.toFixed(4))
    root.current?.style.setProperty('--py', drift.y.toFixed(4))
  }, [])

  useEffect(() => {
    if (loaded) return
    let live = true
    loadLayers().then(() => live && setReady(true))
    return () => {
      live = false
    }
  }, [])

  useEffect(() => {
    const el = root.current
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

    const now = drift
    const target = { ...drift }
    let frame = 0

    // Eases toward the target and stops once there, so an idle page draws nothing.
    const tick = () => {
      now.x += (target.x - now.x) * 0.08
      now.y += (target.y - now.y) * 0.08
      el.style.setProperty('--px', now.x.toFixed(4))
      el.style.setProperty('--py', now.y.toFixed(4))
      const settled = Math.abs(target.x - now.x) < 0.001 && Math.abs(target.y - now.y) < 0.001
      frame = settled ? 0 : requestAnimationFrame(tick)
    }
    const aim = (x: number, y: number) => {
      target.x = clamp(x)
      target.y = clamp(y)
      if (!frame) frame = requestAnimationFrame(tick)
    }

    const onPointer = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse' && e.pointerType !== 'pen') return
      aim((e.clientX / window.innerWidth) * 2 - 1, (e.clientY / window.innerHeight) * 2 - 1)
    }

    // The first reading is how the phone is held: tilt is measured from there.
    let rest: { beta: number; gamma: number } | null = null
    const onTilt = (e: DeviceOrientationEvent) => {
      if (e.beta === null || e.gamma === null) return
      rest ??= { beta: e.beta, gamma: e.gamma }
      aim((e.gamma - rest.gamma) / TILT_RANGE, (e.beta - rest.beta) / TILT_RANGE)
    }
    // iOS only reports tilt after a permission prompt: skip it there rather than ask.
    const tilt =
      'DeviceOrientationEvent' in window &&
      typeof (DeviceOrientationEvent as unknown as { requestPermission?: unknown }).requestPermission !==
        'function'

    window.addEventListener('pointermove', onPointer, { passive: true })
    if (tilt) window.addEventListener('deviceorientation', onTilt, { passive: true })
    return () => {
      window.removeEventListener('pointermove', onPointer)
      window.removeEventListener('deviceorientation', onTilt)
      cancelAnimationFrame(frame)
    }
  }, [])

  return (
    <div ref={root} className={`parallax${ready ? ' ready' : ''}`} aria-hidden="true">
      <img className="parallax-layer" style={depth(0.25)} src={back} alt="" />
      <div className="parallax-layer" style={depth(0.55)}>
        {SCENES.map((src, i) => (
          <img key={src} src={src} alt="" className={i === scene ? 'on' : undefined} />
        ))}
      </div>
      <img className="parallax-layer" style={depth(1)} src={front} alt="" />
    </div>
  )
}
