const API = '/api/sources'

export type SourceHealth = 'unknown' | 'healthy' | 'degraded' | 'failing' | 'broken'

export type SourceRelevance = {
  job_count: number
  evaluated_count: number
  /** Mean match probability (0-1) of the source's jobs against the latest profile. */
  avg_match: number | null
  /** Share (0-1) of evaluated jobs scored as a good match. */
  good_match_share: number | null
}

export type Source = {
  /** The scraper's source key; the stable identifier used by the scrape API. */
  key: string
  name: string
  url: string | null
  /** The user's subscription: only enabled sources' postings are pulled from the feed. */
  enabled: boolean
  /** Problem of the source on the scraper (or "not offered by the job feed"). */
  module_error: string | null
  health: SourceHealth
  last_run_at: string | null
  last_success_at: string | null
  last_error: string | null
  last_scraped_count: number | null
  last_new_count: number | null
  /** How often the scraper scrapes the source (its setting; read-only here). */
  interval_seconds: number | null
  /** When the scraper runs the source next. */
  next_scrape_at: string | null
  /** Last sync at which postings of this source were missed (pruned while not syncing). */
  truncated_at: string | null
  updated_at: string
  relevance: SourceRelevance
}

export type SourceUpdate = {
  enabled: boolean
}

/** The job feed connection (the scraper service). */
export type FeedStatus = {
  scraper_url: string
  /** A scraper token is configured (a managed service requires one). */
  authenticated: boolean
  reachable: boolean
  version: string | null
  retention_days: number | null
  capabilities: { run_now: boolean; extract: boolean; enrich: boolean }
  /** Why the scraper could not be reached just now. */
  error: string | null
  last_sync_at: string | null
  /** Error of the last feed sync; null when it succeeded. */
  last_sync_error: string | null
}

async function parse<T>(res: Response): Promise<T> {
  if (res.ok) return (await res.json()) as T
  let message = `HTTP ${res.status}`
  try {
    const detail = (await res.json())?.detail
    if (typeof detail === 'string') message = detail
  } catch {
    // keep the status message
  }
  throw new Error(message)
}

export const sourcesApi = {
  list: (signal?: AbortSignal) => fetch(API, { signal }).then((r) => parse<Source[]>(r)),
  feed: (signal?: AbortSignal) => fetch(`${API}/feed`, { signal }).then((r) => parse<FeedStatus>(r)),
  update: (key: string, patch: SourceUpdate) =>
    fetch(`${API}/${encodeURIComponent(key)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }).then((r) => parse<Source>(r)),
}
