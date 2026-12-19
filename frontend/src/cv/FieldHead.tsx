import type { ReactNode } from 'react'
import SaveSlide, { type Revert, SaveAnnouncement } from '../shell/SaveSlide.tsx'
import type { SaveState } from '../shell/useSaveState.ts'

/** The label above something of the CV that can be edited: it shows its saves, and once it is
 * the user's own a dot, which reverts it. */
export default function FieldHead({
  label,
  htmlFor,
  state,
  revert,
  children,
}: {
  label: string
  /** The field it labels, if that is a form field. */
  htmlFor?: string
  state: SaveState
  revert: Revert
  /** On the right of the label. */
  children?: ReactNode
}) {
  return (
    <div className="pl-edit-head">
      <SaveSlide state={state} revert={revert}>
        {htmlFor ? (
          <label className="pl-field" htmlFor={htmlFor}>
            {label}
          </label>
        ) : (
          <span className="pl-field">{label}</span>
        )}
      </SaveSlide>
      <SaveAnnouncement state={state} />
      {children}
    </div>
  )
}
