import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import {
  type Application,
  type ApplicationEvent,
  type PlannedRound,
  type PrepSheet,
  applicationsApi,
  isFinalStatus,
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
 * edited the sheet or something it was made from changed; shows nothing before. */
export default function RegeneratePrep({
  application,
  event,
  held,
  onChange,
}: {
  application: Application
  event: ApplicationEvent | PlannedRound
  /** The round is held: its sheet is not made again. */
  held: boolean
  onChange: (updated: Application) => void
}) {
  const sheet = event.prep_sheet
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (!sheet?.text) return null
  if (sheet.status === 'queued') {
    return (
      <div className="iv-prep-refresh muted" role="status">
        <span className="spinner" aria-hidden="true" /> Updating…
      </div>
    )
  }
  const edited = isEdited(sheet)
  const open = !held && event.title.trim() !== '' && !isFinalStatus(application.status)
  if (!open || (!edited && sheet.changed.length === 0)) return null

  const regenerate = () => {
    if (edited && !window.confirm('Regenerate? Your custom edits will be removed.')) return
    setBusy(true)
    setError(null)
    applicationsApi
      .makePrepSheet(application.id, event.id)
      .then(onChange)
      .catch((e) => setError(describeError(e)))
      .finally(() => setBusy(false))
  }

  return (
    <div className="iv-prep-refresh">
      {error && <span className="error">{error}</span>}
      <button
        type="button"
        className="secondary small"
        onClick={regenerate}
        disabled={busy || !llm.available}
        title={llm.message ?? undefined}
      >
        <RefreshCw size={15} aria-hidden="true" /> Regenerate
      </button>
    </div>
  )
}
