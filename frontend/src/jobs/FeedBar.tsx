import type { FeedStatus } from './feed.ts'

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : 'never'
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
