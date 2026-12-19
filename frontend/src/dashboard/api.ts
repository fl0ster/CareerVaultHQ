/** `stage`: the search continues from it; the others are where flows end. */
export type FlowKind = 'stage' | 'drop' | 'rejected' | 'pending' | 'accepted'

export type FlowNode = {
  id: string
  label: string
  /** 0 = applied; each interview round (1, 2, ...) one column further right. */
  column: number
  kind: FlowKind
}

export type FlowLink = { source: string; target: string; value: number }

/** Sankey graph of the search, from applications through each interview round to outcomes. */
export type Flow = { nodes: FlowNode[]; links: FlowLink[] }

export type DayCount = {
  /** UTC day, `YYYY-MM-DD`. */
  day: string
  /** Jobs first evaluated that day. */
  evaluated: number
  /** Of those, the ones relevant by their newest evaluation. */
  relevant: number
}

export type UpcomingRound = {
  application_id: number
  /** The planned round itself, whose Prepare view it opens. */
  event_id: number
  job_title: string | null
  company: string | null
  /** Kind of round ("Technical", ...); empty when not named. */
  title: string
  /** 1-based round number. */
  round: number
  scheduled_at: string
  /** Only the day of `scheduled_at` is known. */
  date_only: boolean
}

/** See `GET /api/dashboard/stats`. */
export type DashboardStats = {
  flow: Flow
  jobs_inbox: number
  /** Applications whose current state is not final: the four counts below, plus any in a custom status. */
  active: number
  /** Shortlisted, not applied to yet. */
  to_apply: number
  /** Sent, nothing heard back yet. */
  awaiting_reply: number
  interviews: number
  offers: number
  /** Applied applications that heard back (interview, rejection or offer). */
  responded: number
  applied: number
  /** New jobs evaluated per day and how many were relevant, oldest first. */
  daily_jobs: DayCount[]
  /** Scheduled interview rounds from now on, soonest first. */
  upcoming: UpcomingRound[]
}

export const dashboardApi = {
  stats: async (signal?: AbortSignal): Promise<DashboardStats> => {
    const res = await fetch('/api/dashboard/stats', { signal })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return (await res.json()) as DashboardStats
  },
}
