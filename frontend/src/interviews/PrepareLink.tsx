import { ChevronRight } from 'lucide-react'
import type { PrepSheet } from '../applications/api.ts'
import { pageHref } from '../shell/nav.ts'

/** Where a round's Prepare view lives: `#/interviews/<application>/<round>`. */
const prepHref = (applicationId: number, eventId: number) => `${pageHref('interviews', applicationId)}/${eventId}`

/** "Prepare ›": opens a round's Prepare view (its prep sheet). A dot once the sheet is ready, a
 * spinner while it is being made. Used on the interview card and in the application's rounds. */
export default function PrepareLink({
  applicationId,
  eventId,
  sheet,
  label,
}: {
  applicationId: number
  eventId: number
  sheet: PrepSheet | null
  /** Names the round for screen readers ("round 2"). */
  label?: string
}) {
  const state = sheet?.status === 'queued' ? 'prep sheet in progress' : sheet?.text ? 'prep sheet ready' : null
  return (
    <a className="iv-prepare" href={prepHref(applicationId, eventId)} title={state ? `Prepare (${state})` : 'Prepare'}>
      {sheet?.status === 'queued' ? (
        <span className="spinner" aria-hidden="true" />
      ) : (
        sheet?.text && <span className="iv-prepare-dot" aria-hidden="true" />
      )}
      Prepare
      {(label || state) && <span className="sr-only">{[label && ` for ${label}`, state && ` (${state})`].join('')}</span>}
      <ChevronRight size={16} aria-hidden="true" />
    </a>
  )
}
