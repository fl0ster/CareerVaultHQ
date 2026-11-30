import { useEffect, useState } from 'react'
import { sourcesApi, type FeedStatus, type Source } from './api.ts'
import { useScrapeJob } from '../tools/useScrapeJob.ts'
import './sources.css'
import EmptyState from '../mascot/EmptyState.tsx'

const HEALTH_LABEL: Record<Source['health'], string> = {
  unknown: 'never run',
  healthy: 'healthy',
  degraded: 'degraded',
  failing: 'failing',
  broken: 'broken',
}

function percent(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)}%`
}

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : '—'
}

function formatInterval(seconds: number): string {
  if (seconds % 3600 === 0) return `${seconds / 3600} h`
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`
  return `${Math.floor(seconds / 3600)} h ${Math.round((seconds % 3600) / 60)} min`
}

/** "bundled" for the scraper container next to the app, "managed" for a remote service. */
function feedKind(feed: FeedStatus): string {
  return feed.authenticated ? 'managed' : 'bundled'
}

function FeedLine({ feed }: { feed: FeedStatus | null }) {
  if (!feed) return null
  const problem = feed.reachable ? feed.last_sync_error : feed.error
  return (
    <p className="feed-status muted">
      Job feed: <strong>{feedKind(feed)}</strong> <code>{feed.scraper_url}</code>
      {feed.reachable ? (
        <span className="badge health-healthy">connected</span>
      ) : (
        <span className="badge health-broken">unreachable</span>
      )}
      {' · '}last sync {when(feed.last_sync_at)}
      {feed.retention_days !== null && ` · keeps ${feed.retention_days} days`}
      {problem && <span className="source-error">{problem}</span>}
    </p>
  )
}

type Props = {
  source: Source
  busy: boolean
  canRun: boolean
  onChange: (s: Source) => void
  onScrape: () => void
  onError: (m: string) => void
}

function SourceRow({ source, busy, canRun, onChange, onScrape, onError }: Props) {
  const [saving, setSaving] = useState(false)

  const setEnabled = async (enabled: boolean) => {
    setSaving(true)
    try {
      onChange(await sourcesApi.update(source.key, { enabled }))
    } catch (e) {
      onError(`Could not update ${source.name}: ${String(e)}`)
    } finally {
      setSaving(false)
    }
  }

  const broken = source.module_error !== null
  const title = source.module_error ?? source.last_error ?? undefined
  const rel = source.relevance

  return (
    <tr className={source.enabled ? undefined : 'disabled'}>
      <td>
        <div className="source-name">
          {source.url ? (
            <a href={source.url} target="_blank" rel="noreferrer">{source.name}</a>
          ) : (
            source.name
          )}
          <code>{source.key}</code>
        </div>
      </td>
      <td>
        <input
          type="checkbox"
          checked={source.enabled}
          disabled={saving}
          onChange={(e) => setEnabled(e.target.checked)}
          aria-label={`Subscribe to ${source.name}`}
        />
      </td>
      <td>
        <span className={`badge health-${source.health}`} title={title}>
          {HEALTH_LABEL[source.health]}
        </span>
        {title && <div className="source-error">{title}</div>}
        {source.truncated_at && (
          <div className="muted" title={`Noticed at ${when(source.truncated_at)}`}>
            Some older postings were missed while the feed was not synced.
          </div>
        )}
      </td>
      <td>
        {when(source.last_run_at)}
        {source.last_run_at && (
          <div className="muted">
            {source.last_scraped_count ?? 0} listed, {source.last_new_count ?? 0} new
          </div>
        )}
      </td>
      <td>
        {rel.evaluated_count > 0 ? (
          <>
            <strong>{percent(rel.avg_match)}</strong> avg
            <div className="muted">
              {percent(rel.good_match_share)} good · {rel.evaluated_count}/{rel.job_count} scored
            </div>
          </>
        ) : (
          <span className="muted">{rel.job_count} jobs, none scored</span>
        )}
      </td>
      <td>
        {source.interval_seconds !== null ? formatInterval(source.interval_seconds) : '—'}
        <div className="muted">
          {broken ? 'not scheduled' : source.next_scrape_at ? `next ${when(source.next_scrape_at)}` : 'planning…'}
        </div>
      </td>
      <td>
        {canRun && (
          <button type="button" className="secondary" disabled={busy || broken} onClick={onScrape}>
            Scrape
          </button>
        )}
      </td>
    </tr>
  )
}

export default function SourcesPage() {
  const [sources, setSources] = useState<Source[]>([])
  const [feed, setFeed] = useState<FeedStatus | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [refresh, setRefresh] = useState(0)
  const { job, error: jobError, done, running, start } = useScrapeJob()
  // Health, counts and the last sync change once a job finishes, so its id reloads the page.
  const finishedJob = done ? job?.job_id : null

  useEffect(() => {
    const controller = new AbortController()
    sourcesApi
      .list(controller.signal)
      .then((rows) => {
        setSources(rows)
        setError(null)
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(`Could not load sources: ${String(e)}`)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoaded(true)
      })
    sourcesApi
      .feed(controller.signal)
      .then(setFeed)
      .catch(() => {
        if (!controller.signal.aborted) setFeed(null)
      })
    return () => controller.abort()
  }, [refresh, finishedJob])

  const replace = (row: Source) =>
    setSources((prev) => prev.map((s) => (s.key === row.key ? row : s)))

  const canRun = feed?.capabilities.run_now ?? false
  const shownError = error ?? jobError

  return (
    <>
      <div className="sources-toolbar">
        <button type="button" disabled={running} onClick={() => start(null)}>
          {running ? (canRun ? 'Scraping…' : 'Syncing…') : canRun ? 'Scrape all subscribed' : 'Sync now'}
        </button>
        <button type="button" className="secondary" onClick={() => setRefresh((n) => n + 1)}>
          Refresh
        </button>
        {job && (
          <span className="muted">
            {job.source ?? 'all'}: <span className={`badge ${job.status}`}>{job.status}</span>
            {!done && <span className="spinner" aria-hidden="true" />}
            {job.status === 'finished' && ` ${job.count ?? 0} postings`}
          </span>
        )}
      </div>

      <FeedLine feed={feed} />

      {shownError && <p className="error">{shownError}</p>}

      {loaded && sources.length === 0 ? (
        <EmptyState>No sources yet. The job feed lists them once the scraper is reachable.</EmptyState>
      ) : (
        <table className="sources">
          <thead>
            <tr>
              <th>Source</th>
              <th>On</th>
              <th>Health</th>
              <th>Last run</th>
              <th>Relevance</th>
              <th>Every</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {sources.map((s) => (
              <SourceRow
                key={s.key}
                source={s}
                busy={running}
                canRun={canRun}
                onChange={replace}
                onScrape={() => start(s.key)}
                onError={setError}
              />
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}
