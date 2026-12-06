import { useEffect, useRef, useState } from 'react'

/** `iso` until `now`, as `42s` or `3m 5s`; null without a time. */
export function elapsed(iso: string | null | undefined, now: number): string | null {
  if (!iso) return null
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  return `${minutes}m ${seconds % 60}s`
}

export function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? '' : 's'}`
}

const CELEBRATE_DELAY_MS = 2000

/**
 * Whether the magpie celebrates: once the whole batch of work is done. It waits for the queue
 * to stay empty for a moment, so jobs queued back-to-back don't each set off a celebration.
 * `busyKey` changes whenever the queue does; `ready` is false while the status is unknown or failing.
 */
export function useCelebration(busy: boolean, busyKey: string, ready: boolean) {
  const hadWork = useRef(false)
  const [celebrating, setCelebrating] = useState(false)
  const [prevBusyKey, setPrevBusyKey] = useState(busyKey)
  if (busyKey !== prevBusyKey) {
    setPrevBusyKey(busyKey)
    // The queue changed: drop any celebration in progress.
    if (celebrating) setCelebrating(false)
  }

  useEffect(() => {
    if (busy) {
      hadWork.current = true
      return
    }
    if (!hadWork.current || !ready) return
    const timer = setTimeout(() => {
      hadWork.current = false
      setCelebrating(true)
    }, CELEBRATE_DELAY_MS)
    return () => clearTimeout(timer)
  }, [busy, busyKey, ready])

  return [celebrating, () => setCelebrating(false)] as const
}
