import { useState } from 'react'
import { Bookmark } from 'lucide-react'
import { type Application, type ApplicationEvent, type PlannedRound, applicationsApi } from '../applications/api.ts'
import { describeError } from '../cv/api.ts'

/** Bookmarks an interview round, which lists it under Interviews in the side menu. Stands in
 * the top right of the Prepare view: an outline, filled in once bookmarked. */
export default function BookmarkRound({
  application,
  event,
  onChange,
}: {
  application: Application
  event: ApplicationEvent | PlannedRound
  onChange: (updated: Application) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const toggle = () => {
    if (busy) return
    setBusy(true)
    setError(null)
    applicationsApi
      .updateEvent(application.id, event.id, { bookmarked: !event.bookmarked })
      .then(onChange)
      .catch((e) => setError(describeError(e)))
      .finally(() => setBusy(false))
  }

  return (
    <div className="iv-bookmark">
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
      <button
        type="button"
        className="icon-button"
        aria-label="Bookmark this round"
        aria-pressed={event.bookmarked}
        title={event.bookmarked ? 'Remove the bookmark' : 'Bookmark this round'}
        onClick={toggle}
      >
        <Bookmark size={20} strokeWidth={1.8} fill={event.bookmarked ? 'currentColor' : 'none'} aria-hidden="true" />
      </button>
    </div>
  )
}
