import { useState } from 'react'
import { describeError } from '../cv/api.ts'
import './bookmark-ribbon.css'

const RIBBON = 'M1 0V32L11 24.5L21 32V0'

/** Bookmarks what a detail card shows (an application, an interview round), which lists it in
 * the side menu. Stands in the card's top right as a ribbon hanging from its edge: an outline,
 * with the filled ribbon sliding down over it once bookmarked. The card has to be positioned. */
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
  // The state just asked for, so the ribbon moves on the click rather than once it is saved
  const [target, setTarget] = useState<boolean | null>(null)
  if (target === bookmarked) setTarget(null)
  const shown = target ?? bookmarked

  const toggle = () => {
    if (busy) return
    setBusy(true)
    setError(null)
    setTarget(!shown)
    onToggle(!shown)
      .catch((e) => {
        setTarget(null)
        setError(describeError(e))
      })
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
        aria-pressed={shown}
        title={shown ? 'Remove the bookmark' : label}
        onClick={toggle}
      >
        <svg width="22" height="34" viewBox="0 0 22 34" fill="none" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
          <path className="bookmark-ribbon-outline" d={RIBBON} stroke="currentColor" />
          <path className="bookmark-ribbon-fill" d={RIBBON} />
        </svg>
      </button>
    </div>
  )
}
