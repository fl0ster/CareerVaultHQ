import type { ReactNode } from 'react'
import { Check } from 'lucide-react'
import type { SaveState } from './useSaveState.ts'

/** The title of a question's card, or a question to ask. While it or its answer is saved it slides aside for a spinner, then a
 * check. It slides into room kept free for it, so its lines never break anew. */
export default function CardTitle({ state, editing = false, children }: { state: SaveState; editing?: boolean; children: ReactNode }) {
  return (
    <span
      className="prep-card-main prep-card-title"
      data-save={state ?? undefined}
      // Clicks and spaces are for the text being edited, not for closing the card.
      onClick={editing ? (e) => e.preventDefault() : undefined}
      onKeyUp={editing ? (e) => e.key === ' ' && e.preventDefault() : undefined}
    >
      <span className="prep-save" aria-hidden="true">
        <span className="spinner" />
        <Check size={17} strokeWidth={3} />
      </span>
      <span className="prep-card-slide">{children}</span>
    </span>
  )
}

/** The same for screen readers; outside the summary, whose name it would change. */
export function SaveAnnouncement({ state }: { state: SaveState }) {
  return (
    <span className="sr-only" role="status">
      {state === 'saving' ? 'Saving…' : state === 'saved' ? 'Saved' : ''}
    </span>
  )
}
