import { useEffect, useState } from 'react'
import { QUEUE_JOB_FINISHED } from '../queue/api.ts'
import { activityApi, type ActivitySummary } from './api.ts'
import { isAway, onBack } from '../shell/useIdle.ts'

/** While Pica stays visible, a visit every five minutes keeps new jobs coming. */
const HEARTBEAT_MS = 5 * 60_000
/** Coming back to the tab counts as a visit at most this often. */
const MIN_GAP_MS = 60_000

let lastVisitAt = 0

/**
 * The managed service runs no scheduler: the user's visits queue the feed sync, scoring and
 * Gmail checks (backend: app/scheduler/visit.py). This sends them: on opening Pica, on coming
 * back to the tab and every few minutes while it is visible. Nothing is sent while the tab is
 * hidden, nor (managed) after 10 minutes without input. Returns today's summary, refreshed
 * whenever a background job finishes.
 */
export function useActivity() {
  const [summary, setSummary] = useState<ActivitySummary | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const show = (request: Promise<ActivitySummary>) =>
      request.then(
        (next) => {
          if (cancelled) return
          setSummary(next)
          setError(null)
        },
        (e) => {
          if (!cancelled) setError(e instanceof Error ? e.message : String(e))
        },
      )

    const visit = () => {
      if (isAway()) return
      if (Date.now() - lastVisitAt < MIN_GAP_MS) {
        show(activityApi.summary())
        return
      }
      lastVisitAt = Date.now()
      show(activityApi.visit())
    }
    const refresh = () => show(activityApi.summary())
    const onVisible = () => {
      if (!isAway()) visit()
    }

    visit()
    const heartbeat = window.setInterval(() => {
      if (!isAway()) {
        lastVisitAt = Date.now()
        show(activityApi.visit())
      }
    }, HEARTBEAT_MS)
    const stopBack = onBack(onVisible)
    window.addEventListener(QUEUE_JOB_FINISHED, refresh)
    return () => {
      cancelled = true
      window.clearInterval(heartbeat)
      stopBack()
      window.removeEventListener(QUEUE_JOB_FINISHED, refresh)
    }
  }, [])

  return { summary, error }
}
