import { useState } from 'react'
import { describeError } from '../cv/api.ts'
import './bookmark-ribbon.css'

/** Bookmarks what a detail card shows (an application, an interview round), which lists it in
 * the side menu. Stands in the card's top right as a ribbon hanging from its edge: an outline,
 * filled in once bookmarked. The card has to be positioned. */
export default function BookmarkRibbon({
  label,
  bookmarked,
  onToggle,
}: {
  /** What pressing it does: "Bookmark this round". */
  label: string
  bookmarked: boolean
  /** Saves the new state. */
  onToggle: (bookmarked: boolean) => Promise<void>
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const toggle = () => {
    if (busy) return
    setBusy(true)
    setError(null)
    onToggle(!bookmarked)
      .catch((e) => setError(describeError(e)))
      .finally(() => setBusy(false))
  }

  return (
    <div className="bookmark-ribbon">
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
      <button
        type="button"
        aria-label={label}
        aria-pressed={bookmarked}
        title={bookmarked ? 'Remove the bookmark' : label}
        onClick={toggle}
      >
        <svg width="22" height="34" viewBox="0 0 22 34" fill={bookmarked ? 'currentColor' : 'none'} aria-hidden="true">
          <path d="M1 0V32L11 24.5L21 32V0" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
        </svg>
      </button>
    </div>
  )
}
