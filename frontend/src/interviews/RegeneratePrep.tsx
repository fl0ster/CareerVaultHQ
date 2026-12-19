import { type RefObject, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import {
  type Application,
  type ApplicationEvent,
  type PlannedRound,
  type PrepSheet,
  applicationsApi,
} from '../applications/api.ts'
import { describeError } from '../cv/api.ts'
import { useLlm } from '../llm/store.ts'

/** The user changed, removed or added something since the sheet was made. */
const isEdited = (sheet: PrepSheet) =>
  sheet.edited ||
  sheet.own_questions.length > 0 ||
  Object.keys(sheet.answers).length > 0 ||
  Object.entries(sheet.questions).some(([original, wording]) => wording !== original)

/** Makes a round's prep sheet again from scratch. Stands in the Prepare view's header once the user
 * edited the sheet (also of a held round) or something it was made from changed; shows nothing before. */
export default function RegeneratePrep({
  application,
  event,
  saves,
  busy,
  onBusy,
  onChange,
}: {
  application: Application
  event: ApplicationEvent | PlannedRound
  /** Edits to the sheet being stored. */
  saves: RefObject<Set<Promise<unknown>>>
  /** The new sheet is being asked for. */
  busy: boolean
  onBusy: (busy: boolean) => void
  onChange: (updated: Application) => void
}) {
  const sheet = event.prep_sheet
  const llm = useLlm()
  const [error, setError] = useState<string | null>(null)
  if (!sheet?.text) return null
  if (busy || sheet.status === 'queued') {
    return (
      <div className="iv-prep-refresh muted" role="status">
        <span className="spinner" aria-hidden="true" /> {busy || sheet.replacing ? 'Regenerating…' : 'Updating…'}
      </div>
    )
  }
  const edited = isEdited(sheet)
  // Without a type there is nothing to make it for.
  if (!event.title.trim() || (!edited && sheet.changed.length === 0)) return null

  const regenerate = () => {
    // Clicking the button leaves the text being edited, which may still be on its way.
    const pending = [...saves.current]
    if ((edited || pending.length > 0) && !window.confirm('Regenerate? Your custom edits will be removed.')) return
    onBusy(true)
    setError(null)
    Promise.allSettled(pending)
      .then(() => applicationsApi.makePrepSheet(application.id, event.id))
      .then(onChange)
      .catch((e) => setError(describeError(e)))
      .finally(() => onBusy(false))
  }

  return (
    <div className="iv-prep-refresh">
      {error && <span className="error">{error}</span>}
      <button
        type="button"
        className="secondary small"
        onClick={regenerate}
        disabled={!llm.available}
        title={llm.message ?? undefined}
      >
        <RefreshCw size={15} aria-hidden="true" /> Regenerate
      </button>
    </div>
  )
}
