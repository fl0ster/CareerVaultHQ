import type { Allowance } from '../cost/api.ts'

/** The managed service's visits (backend: app/api/routes/activity.py). */
export type ActivitySummary = {
  /** What this visit queued: `feed`, `evaluate`, `gmail`, `cleanup`. */
  started: string[]
  found_today: number
  scored_today: number
  strong_today: number
  /** Jobs scored automatically per day; null means no cap. */
  daily_cap: number | null
  /** When a visit next looks for new jobs; null means on the next one. */
  next_check_at: string | null
  allowance: Allowance
  /** Why nothing more gets scored today (the daily cap, or the month's AI allowance). */
  resting: string | null
}

async function parse(res: Response): Promise<ActivitySummary> {
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return (await res.json()) as ActivitySummary
}

export const activityApi = {
  /** Count a visit and queue the periodic work that is due. */
  visit: () => fetch('/api/activity', { method: 'POST' }).then(parse),
  /** Today's summary, without counting a visit. */
  summary: () => fetch('/api/activity').then(parse),
}
