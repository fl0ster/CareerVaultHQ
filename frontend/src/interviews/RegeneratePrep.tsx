import { useState } from 'react'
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

const RECORDS = {
  cv: 'CV for this role',
  posting: 'job posting',
  history: 'career history',
  journal: 'journal',
}

/** Why the sheet is out of date, in a few words. */
function reason(changed: PrepSheet['changed'], roundType: string): string {
  if (changed.includes('round')) return `This round is now ${roundType}`
  const records = changed.flatMap((c) => (c in RECORDS ? [RECORDS[c as keyof typeof RECORDS]] : []))
  if (records.length === 0) return 'Made by an earlier version'
  const last = records.pop()
  return `Changed since: ${records.length ? `${records.join(', ')} and ${last}` : last}`
}

/** Offers to make a round's prep sheet again, only once something it was made from changed.
 * Stands in the Prepare view's header; shows nothing while the sheet is up to date. */
export default function RegeneratePrep({
  application,
  event,
  onChange,
}: {
  application: Application
  event: ApplicationEvent | PlannedRound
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
  if (sheet.changed.length === 0) return null

  const regenerate = () => {
    const edited = sheet.edited || Object.keys(sheet.answers).length > 0
    const kept = sheet.own_questions.length > 0 ? ' The questions you added stay.' : ''
    if (edited && !window.confirm(`Make a new prep sheet? The answers you edited will be replaced.${kept}`)) return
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
      {error ? <span className="error">{error}</span> : <span className="muted">{reason(sheet.changed, event.title.trim())}</span>}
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
