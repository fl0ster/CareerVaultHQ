import { useCallback, useEffect, useState } from 'react'
import { createStore, useStore } from '../shell/store.ts'
import { isTerminal } from '../tools/api.ts'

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

export type SyncJob = {
  job_id: string
  status: string
  /** Postings read and jobs created, once finished. */
  count: number | null
  new: number | null
  error: string | null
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
  sync: () => fetch(`${API}/sync`, { method: 'POST' }).then((r) => parse<SyncJob>(r)),
  syncJob: (jobId: string) => fetch(`${API}/sync/${encodeURIComponent(jobId)}`).then((r) => parse<SyncJob>(r)),
}

type SyncState = { job: SyncJob | null; error: string | null; starting: boolean }

/** The last sync, kept outside the page so leaving Jobs and coming back still follows it. */
const syncStore = createStore<SyncState>({ job: null, error: null, starting: false })
const update = (patch: Partial<SyncState>) => syncStore.set((prev) => ({ ...prev, ...patch }))

/** Starts a feed sync and follows it until it ends; ``onDone`` runs once it finished. */
export function useFeedSync(onDone: () => void) {
  const { job, error, starting } = useStore(syncStore)
  const jobId = job?.job_id
  const done = job ? isTerminal(job.status) : false
  const running = starting || (!!job && !done)

  useEffect(() => {
    if (!jobId || done) return
    let cancelled = false
    let timer: number | undefined
    const poll = async () => {
      try {
        const info = await feedApi.syncJob(jobId)
        if (cancelled) return
        update({ job: info })
        if (isTerminal(info.status)) onDone()
        else timer = window.setTimeout(poll, 1500)
      } catch (e) {
        if (!cancelled) update({ error: `Could not follow the sync: ${String(e)}` })
      }
    }
    timer = window.setTimeout(poll, 1000)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [jobId, done, onDone])

  const start = useCallback(async () => {
    update({ error: null, job: null, starting: true })
    try {
      update({ job: await feedApi.sync() })
    } catch (e) {
      update({ error: e instanceof Error ? e.message : String(e) })
    } finally {
      update({ starting: false })
    }
  }, [])

  return { job, error, done, running, start }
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

/** Feed status and syncing for the Jobs page: ``problems`` is empty unless something is
 * wrong; ``onSynced`` (reloading the job list) runs after each finished sync. */
export function useFeed(onSynced: () => void) {
  const [feed, setFeed] = useState<FeedStatus | null>(null)
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const load = () =>
      feedApi
        .status(controller.signal)
        .then(setFeed)
        .catch(() => {
          /* keep the last status; the next check tries again */
        })
    load()
    const timer = window.setInterval(load, STATUS_INTERVAL)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [refresh])

  const synced = useCallback(() => {
    onSynced()
    setRefresh((n) => n + 1)
  }, [onSynced])
  const { job, error, running, start } = useFeedSync(synced)

  const problems = feed ? feedIssues(feed) : []
  if (job?.status === 'failed') problems.unshift(`The sync failed: ${job.error ?? 'unknown error'}`)
  if (error) problems.unshift(error)
  return { feed, problems, running, sync: start }
}
