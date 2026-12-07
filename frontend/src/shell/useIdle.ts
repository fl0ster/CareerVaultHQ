import { useEffect } from 'react'

/**
 * "Away": the tab is hidden or, on the managed service, nobody has touched Pica for
 * `IDLE_MS`. Pollers skip their requests while away and catch up when the user is back
 * (`onBack`). The managed service's database pauses only once no request has reached it for
 * a while, and it bills by the hour while awake: a tab left open must not keep it up.
 */
export const IDLE_MS = 10 * 60_000

/** Fired on `window` when input comes after `IDLE_MS` without any. */
const BACK_FROM_IDLE = 'pica:back-from-idle'

const INPUT_EVENTS = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'scroll', 'touchstart'] as const

let tracking = false
let lastInputAt = Date.now()

const idle = () => tracking && Date.now() - lastInputAt >= IDLE_MS

export function isAway(): boolean {
  return document.hidden || idle()
}

function onInput() {
  const wasIdle = idle()
  lastInputAt = Date.now()
  if (wasIdle) window.dispatchEvent(new Event(BACK_FROM_IDLE))
}

/** Counts inactivity as away (the managed service). Call once, high in the tree. */
export function useIdleTracking(enabled: boolean) {
  useEffect(() => {
    if (!enabled) return
    tracking = true
    lastInputAt = Date.now()
    for (const name of INPUT_EVENTS) window.addEventListener(name, onInput, { passive: true, capture: true })
    return () => {
      tracking = false
      for (const name of INPUT_EVENTS) window.removeEventListener(name, onInput, { capture: true })
    }
  }, [enabled])
}

/** Calls `callback` when the user is back: the tab shown again, or input after idling. */
export function onBack(callback: () => void): () => void {
  const handler = () => {
    if (!isAway()) callback()
  }
  document.addEventListener('visibilitychange', handler)
  window.addEventListener(BACK_FROM_IDLE, handler)
  return () => {
    document.removeEventListener('visibilitychange', handler)
    window.removeEventListener(BACK_FROM_IDLE, handler)
  }
}
