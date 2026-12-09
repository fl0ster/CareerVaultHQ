import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import rigJson from './rig/magpie.json?raw'
import rigAtlas from './rig/magpie.atlas?raw'
import rigImage from './rig/magpie.png'
import markImage from './rig/magpie-mark.png'
import { MARK_RATIO } from './rig/mark.ts'
import { loadRig, SpinePlayer, type Rig } from './spine/player.ts'
import './mascot.css'

/**
 * Worker moods, plus `weekend` (a beach day: Hawaiian shirt, coconut drink) for the weekend work log and
 * page empty states, and `hungry` (pecking the bare ground, tummy rumbling) for when the LLM credits have run out.
 */
export type Mood = 'idle' | 'working' | 'waiting' | 'error' | 'weekend' | 'hungry'

type Props = {
  mood?: Mood
  /** Rendered height in px (and width, for the full bird). */
  size?: number
  /** Only the head, for the brand mark and counters. A static image, never animated. */
  head?: boolean
  /** Play the one-shot celebration (turning rays, party hat, blowout toot, confetti; ends in the idle pose). Fires `onCelebrateEnd` when it ends; set it back to false to rearm. */
  celebrate?: boolean
  onCelebrateEnd?: () => void
  /** One still frame of the mood, never ticking (as under reduced motion). For small birds that may repeat on a screen. */
  still?: boolean
  className?: string
}

/** Moods that blink on top of their loop. */
const BLINKS: Record<Mood, boolean> = {
  idle: true,
  working: true,
  waiting: true,
  error: false,
  weekend: true,
  hungry: true,
}

/** The frame shown for each mood when motion is reduced. */
const STILL_AT: Record<Mood, number> = { idle: 0, working: 0.8, waiting: 0.8, error: 1.2, weekend: 0, hungry: 1.95 }

const reducedQuery = '(prefers-reduced-motion: reduce)'
function subscribeReduced(cb: () => void) {
  const mq = window.matchMedia(reducedQuery)
  mq.addEventListener('change', cb)
  return () => mq.removeEventListener('change', cb)
}
const getReduced = () => window.matchMedia(reducedQuery).matches

/**
 * Pica's magpie. The full bird is a Spine cutout rig (src/mascot/rig, built by
 * design/mascot/tools/build_rig.py) played on a canvas, with one animation per
 * worker mood. The head is a static image. Usage rules: design/mascot-brand-guide.md.
 */
export default function Magpie({ head = false, ...props }: Props) {
  if (head) {
    const size = props.size ?? 48
    return (
      <img
        className={`magpie magpie-head ${props.className ?? ''}`}
        src={markImage}
        width={Math.round(size * MARK_RATIO)}
        height={size}
        alt=""
        aria-hidden="true"
        draggable={false}
      />
    )
  }
  return <MagpieRig {...props} />
}

function MagpieRig({
  mood = 'idle',
  size = 48,
  celebrate = false,
  onCelebrateEnd,
  still = false,
  className = '',
}: Omit<Props, 'head'>) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const reduced = useSyncExternalStore(subscribeReduced, getReduced, () => false) || still
  const [rig, setRig] = useState<Rig | null>(null)
  const [player, setPlayer] = useState<SpinePlayer | null>(null)
  const onEnd = useRef(onCelebrateEnd)
  const moodRef = useRef(mood)

  useEffect(() => {
    onEnd.current = onCelebrateEnd
    moodRef.current = mood
  })

  useEffect(() => {
    let live = true
    loadRig(rigJson, rigAtlas, rigImage).then((r) => live && setRig(r))
    return () => {
      live = false
    }
  }, [])

  // One player per canvas; rebuilt when reduced motion flips.
  useEffect(() => {
    if (!rig || !canvas.current) return
    const p = new SpinePlayer(canvas.current, rig, { still: reduced })
    setPlayer(p)
    return () => {
      p.dispose()
      setPlayer(null)
    }
  }, [rig, reduced])

  useEffect(() => {
    player?.resize(size)
  }, [player, size])

  // The mood loop. A running celebration finishes first and then mixes back in.
  const celebrating = useRef(false)
  useEffect(() => {
    if (!player || celebrating.current) return
    player.play(mood, { at: reduced ? STILL_AT[mood] : Math.random() * 0.5 })
    player.setOverlay(BLINKS[mood] ? 'blink' : null)
  }, [player, mood, reduced])

  useEffect(() => {
    if (!player) return
    if (!celebrate) {
      // Called off mid-celebration (the queue got busy again): straight back to the mood.
      if (celebrating.current) {
        celebrating.current = false
        player.play(moodRef.current)
        player.setOverlay(BLINKS[moodRef.current] ? 'blink' : null)
      }
      return
    }
    if (reduced) {
      // No celebration without motion: report it done straight away.
      queueMicrotask(() => onEnd.current?.())
      return
    }
    celebrating.current = true
    player.setOverlay(null)
    player.play('celebrate', {
      loop: false,
      onComplete: () => {
        celebrating.current = false
        const m = moodRef.current
        player.play(m)
        player.setOverlay(BLINKS[m] ? 'blink' : null)
        onEnd.current?.()
      },
    })
  }, [player, celebrate, reduced])

  return (
    <canvas
      ref={canvas}
      className={`magpie mood-${mood} ${className}`}
      style={{ width: size, height: size }}
      aria-hidden="true"
    />
  )
}
