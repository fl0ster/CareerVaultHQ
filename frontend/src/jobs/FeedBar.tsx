import { RefreshCw } from 'lucide-react'
import type { FeedStatus } from './feed.ts'

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : 'never'
}

/** The "Sync" button of the Jobs toolbar: pulls new postings from the job feed now. */
export function SyncButton({ running, onSync }: { running: boolean; onSync: () => void }) {
  return (
    <button
      type="button"
      className="secondary small feed-sync"
      disabled={running}
      onClick={onSync}
      title="Pull new jobs from the job feed now"
    >
      <RefreshCw size={14} className={running ? 'spin' : undefined} aria-hidden="true" />
      {running ? 'Syncing…' : 'Sync'}
    </button>
  )
}

/** Shown under the Jobs toolbar only when the job feed or the last sync has a problem. */
export function FeedNotice({ problems, feed }: { problems: string[]; feed: FeedStatus | null }) {
  if (problems.length === 0) return null
  return (
    <div className="feed-issue" role="status">
      {problems.length === 1 ? (
        <p>{problems[0]}</p>
      ) : (
        <ul>
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
      {feed && (
        <span className="feed-issue-meta">
          Last successful sync {when(feed.last_sync_at)} · <code>{feed.scraper_url}</code>
        </span>
      )}
    </div>
  )
}
