import type { ComponentProps } from 'react'
import { Check } from 'lucide-react'
import type { SaveState } from './useSaveState.ts'
import './saveSlide.css'

/** How an autosave shows: the title of what is being saved slides aside for a spinner, then a green
 * check. It slides into room kept free for it, so its lines never break anew. Goes with
 * `useSaveState` and a `SaveAnnouncement`. */
export default function SaveSlide({
  state,
  className = '',
  children,
  ...rest
}: ComponentProps<'span'> & { state: SaveState }) {
  return (
    <span {...rest} className={`save-slide ${className}`} data-save={state ?? undefined}>
      <span className="save-slide-mark" aria-hidden="true">
        <span className="spinner" />
        <Check size={17} strokeWidth={3} />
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
