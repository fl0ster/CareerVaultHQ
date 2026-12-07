import { useEffect, useRef, useState } from 'react'
import { isAway } from '../shell/useIdle.ts'

const API = '/api/feed'

/** The job feed (the scraper service) as the Jobs page sees it. */
export type FeedStatus = {
  /** Nothing to report: shown only when false. */
  ok: boolean
  scraper_url: string
  /** A managed scraper (token configured); else the bundled one. */
  managed: boolean
  reachable: boolean
  /** Why the scraper could not be reached just now. */
  error: string | null
  last_sync_at: string | null
  /** Error of the last sync; null when it succeeded. */
  last_sync_error: string | null
  /** Sources whose postings were missed recently (the app was off longer than the feed keeps them). */
  truncated: { source: string; at: string }[]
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

export const feedApi = {
  status: (signal?: AbortSignal) => fetch(API, { signal }).then((r) => parse<FeedStatus>(r)),
  /** Starts a feed sync now; the server reuses the scheduled one when it is already active. */
  sync: () => fetch(`${API}/sync`, { method: 'POST' }).then((r) => parse<unknown>(r)),
}

/** How often the feed status is re-checked while the Jobs page is open. */
const STATUS_INTERVAL = 5 * 60_000

/** The feed problems worth telling the user about (empty when all is well). */
export function feedIssues(feed: FeedStatus): string[] {
  const scraper = feed.managed ? 'The managed job scraper' : 'The job scraper'
  const out: string[] = []
  if (!feed.reachable) {
    out.push(`${scraper} can't be reached, so no new jobs arrive until it's back.`)
  } else if (feed.last_sync_error) {
    out.push(`The last sync failed: ${feed.last_sync_error}`)
  }
  if (feed.truncated.length > 0) {
    const sources = feed.truncated.map((t) => t.source).join(', ')
    out.push(`Some postings from ${sources} were missed: the app was offline longer than the feed keeps them.`)
  }
  return out
}

/** A sync older than this (the server syncs every 15 min) means the scheduler is not running
 * it: the page then starts one itself, once per visit. */
const STALE_SYNC_MS = 30 * 60_000

/** Feed status for the Jobs page: ``problems`` is empty unless something is wrong. Syncing is
 * done by the server's scheduler; as a safety net, a page opened on a stale feed starts one
 * sync (its results arrive with the page's regular polling). */
export function useFeed() {
  const [feed, setFeed] = useState<FeedStatus | null>(null)
  const nudged = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    const load = () => {
      if (isAway()) return
      feedApi
        .status(controller.signal)
        .then((status) => {
          setFeed(status)
          const last = status.last_sync_at ? Date.parse(status.last_sync_at) : 0
          if (!nudged.current && status.reachable && Date.now() - last > STALE_SYNC_MS) {
            nudged.current = true
            feedApi.sync().catch(() => {
              /* the scheduler or the next visit tries again */
            })
          }
        })
        .catch(() => {
          /* keep the last status; the next check tries again */
        })
    }
    load()
    const timer = window.setInterval(load, STATUS_INTERVAL)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [])

  return { feed, problems: feed ? feedIssues(feed) : [] }
}
