import type { ComponentProps } from 'react'
import { Check, RotateCcw } from 'lucide-react'
import type { SaveState } from './useSaveState.ts'
import './saveSlide.css'

/** A change that can be taken back: while there is one (`edited`), a dot marks it. */
export type Revert = {
  edited: boolean
  onRevert: () => void
  /** What clicking the dot does. */
  label: string
  disabled?: boolean
}

/** How an autosave shows: the title of what is being saved slides aside for a spinner, then a green
 * check. It slides into room kept free for it, so its lines never break anew. Goes with
 * `useSaveState` and a `SaveAnnouncement`.
 *
 * With `revert`, a dot stands there between saves for as long as the item is changed; clicking it
 * takes the change back. It is a button, so not for a title inside a button or summary. */
export default function SaveSlide({
  state,
  revert,
  className = '',
  children,
  ...rest
}: ComponentProps<'span'> & { state: SaveState; revert?: Revert }) {
  return (
    <span {...rest} className={`save-slide ${className}`} data-save={state ?? (revert?.edited ? 'edited' : undefined)}>
      <span className="save-slide-mark">
        <span className="spinner" aria-hidden="true" />
        <Check className="save-slide-check" size={17} strokeWidth={3} aria-hidden="true" />
        {/* Always there, if hidden, so that it fades both ways. */}
        {revert && (
          <button
            type="button"
            className="save-slide-revert"
            onClick={revert.onRevert}
            disabled={revert.disabled}
            title={revert.label}
            aria-label={revert.label}
          >
            <RotateCcw size={15} strokeWidth={2.5} aria-hidden="true" />
          </button>
        )}
      </span>
      <span className="save-slide-text">{children}</span>
    </span>
  )
}

/** The same for screen readers; outside a button or summary, whose name it would change. */
export function SaveAnnouncement({ state }: { state: SaveState }) {
  return (
    <span className="sr-only" role="status">
      {state === 'saving' ? 'Saving…' : state === 'saved' ? 'Saved' : ''}
    </span>
  )
}
