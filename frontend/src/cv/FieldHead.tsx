import type { ReactNode } from 'react'
import SaveSlide, { SaveAnnouncement } from '../shell/SaveSlide.tsx'
import type { SaveState } from '../shell/useSaveState.ts'

/** The label above something of the CV that can be edited: it shows its saves, and a dot once it is
 * the user's own. */
export default function FieldHead({
  label,
  htmlFor,
  edited,
  state,
  children,
}: {
  label: string
  /** The field it labels, if that is a form field. */
  htmlFor?: string
  edited: boolean
  state: SaveState
  /** On the right of the label. */
  children?: ReactNode
}) {
  return (
    <div className="pl-edit-head">
      <SaveSlide state={state}>
        {htmlFor ? (
          <label className="pl-field" htmlFor={htmlFor}>
            {label}
          </label>
        ) : (
          <span className="pl-field">{label}</span>
        )}
        {edited && <span className="pl-edit-dot" title="Edited by you" role="img" aria-label="(edited)" />}
      </SaveSlide>
      <SaveAnnouncement state={state} />
      {children}
    </div>
  )
}
