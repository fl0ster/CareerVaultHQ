import type { ReactNode } from 'react'
import SaveSlide from '../shell/SaveSlide.tsx'
import type { SaveState } from '../shell/useSaveState.ts'

/** The title of a question's card, or a question to ask, which shows the saves of it and its answer. */
export default function CardTitle({ state, editing = false, children }: { state: SaveState; editing?: boolean; children: ReactNode }) {
  return (
    <SaveSlide
      state={state}
      className="prep-card-main prep-card-title"
      // Clicks and spaces are for the text being edited, not for closing the card.
      onClick={editing ? (e) => e.preventDefault() : undefined}
      onKeyUp={editing ? (e) => e.key === ' ' && e.preventDefault() : undefined}
    >
      {children}
    </SaveSlide>
  )
}
