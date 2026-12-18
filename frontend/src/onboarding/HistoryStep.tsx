import { type FormEvent, useState } from 'react'
import { Plus, X } from 'lucide-react'
import { authApi } from '../auth/api.ts'
import { type WorkHistoryExport, workHistoryApi } from '../work-history/api.ts'
import { KINDS } from '../work-history/kinds.ts'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** `<input type="month">`'s "2020-01" as the import format's "Jan 2020". */
const monthLabel = (value: string) => {
  const [year, month] = value.split('-')
  return `${MONTHS[Number(month) - 1]} ${year}`
}

/** "Jan 2020" (or an ISO date) as "2020-01", which sorts; unknown text sorts last. */
const sortKey = (label: string | null) => {
  if (!label) return '9999-99' // ongoing: newest
  const iso = /^(\d{4})-(\d{2})/.exec(label)
  if (iso) return `${iso[1]}-${iso[2]}`
  const [month, year] = label.trim().split(/\s+/)
  const m = MONTHS.findIndex((name) => month?.toLowerCase().startsWith(name.toLowerCase()))
  return m >= 0 && year ? `${year}-${String(m + 1).padStart(2, '0')}` : '0000-00'
}

/** Newest first, as the CV import and My Career list them. */
const newestFirst = (entries: WorkHistoryExport[]) =>
  [...entries].sort(
    (a, b) =>
      sortKey(b.date_end).localeCompare(sortKey(a.date_end)) || sortKey(b.date_start).localeCompare(sortKey(a.date_start)),
  )

type Draft = { role: string; employer: string; start: string; end: string; current: boolean }
const EMPTY: Draft = { role: '', employer: '', start: '', end: '', current: false }

const isBlank = (d: Draft) => !d.role.trim() && !d.employer.trim() && !d.start && !d.end

/** The draft as an entry, or why it can't be one yet. */
function toEntry(d: Draft): WorkHistoryExport | string {
  if (!d.role.trim()) return 'Add the role.'
  if (!d.employer.trim()) return 'Add the company.'
  if (!d.start) return 'Add when you started.'
  if (!d.current && !d.end) return 'Add when it ended, or tick "I work here now".'
  if (!d.current && d.end < d.start) return 'It can’t end before it starts.'
  return {
    kind: 'job',
    role: d.role.trim(),
    employer: d.employer.trim(),
    date_start: monthLabel(d.start),
    date_end: d.current ? null : monthLabel(d.end),
    location: null,
    tech: '',
    context: null,
  }
}

type Props = {
  /** The CV's entries plus any added here; kept by the wizard when the user goes back. */
  entries: WorkHistoryExport[]
  onChange: (entries: WorkHistoryExport[]) => void
  /** Whether the entries came from a CV (changes the wording only). */
  fromCv: boolean
  onBack: () => void
  /** Saved and marked as set up: the app opens. */
  onDone: () => void
}

/**
 * Step 4, the last: the career entries read from the CV to check, or a few positions typed in
 * the simple way (role, company, dates). Skippable: My Career takes them any time.
 */
export default function HistoryStep({ entries, onChange, fromCv, onBack, onDone }: Props) {
  const [draft, setDraft] = useState<Draft>(EMPTY)
  const [adding, setAdding] = useState(entries.length === 0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const add = () => {
    const entry = toEntry(draft)
    if (typeof entry === 'string') {
      setError(entry)
      return null
    }
    const next = newestFirst([...entries, entry])
    onChange(next)
    setDraft(EMPTY)
    setAdding(false)
    setError(null)
    return next
  }

  const finish = async (e: FormEvent) => {
    e.preventDefault()
    // A position typed in but not added yet still counts.
    let all = entries
    if (adding && !isBlank(draft)) {
      const next = add()
      if (!next) return
      all = next
    }
    setBusy(true)
    setError(null)
    try {
      if (all.length > 0) await workHistoryApi.importJson(all, false)
      await authApi.finishOnboarding()
      onDone()
    } catch (err) {
      setError(`Could not save: ${err instanceof Error ? err.message : String(err)}`)
      setBusy(false)
    }
  }

  const set = (patch: Partial<Draft>) => setDraft({ ...draft, ...patch })
  const empty = entries.length === 0 && (!adding || isBlank(draft))

  return (
    <form className="auth-card wizard-card" onSubmit={finish} noValidate>
      <header>
        <h1>Your work history</h1>
        <p className="auth-note">
          {fromCv && entries.length > 0
            ? 'This is what your CV lists. Remove anything that doesn’t belong; you can add the details later in My Career.'
            : 'Add the positions you’ve held, newest first is fine. Just the basics for now, or skip it and add them later.'}
        </p>
      </header>

      {entries.length > 0 && (
        <ul className="wizard-history">
          {entries.map((entry, i) => {
            const kind = KINDS[entry.kind ?? 'job']
            const Icon = kind.icon
            return (
              <li key={`${i}-${entry.role}-${entry.date_start}`}>
                <span className="wizard-history-icon" title={kind.label}>
                  <Icon size={16} aria-label={kind.label} />
                </span>
                <span className="wizard-history-text">
                  <strong>{entry.role}</strong>
                  <span>
                    {entry.employer && `${entry.employer} · `}
                    {entry.date_start}
                    {entry.kind === 'certificate' && !entry.date_end ? '' : ` – ${entry.date_end ?? 'now'}`}
                  </span>
                </span>
                <button
                  type="button"
                  className="wizard-history-remove"
                  aria-label={`Remove ${entry.role}`}
                  title="Remove"
                  onClick={() => onChange(entries.filter((_, j) => j !== i))}
                >
                  <X size={16} />
                </button>
              </li>
            )
          })}
        </ul>
      )}

      {adding ? (
        <fieldset className="wizard-add">
          <legend>{entries.length > 0 ? 'Another position' : 'A position'}</legend>
          <div className="wizard-grid">
            <label>
              <span className="wizard-label">Role</span>
              <input value={draft.role} onChange={(e) => set({ role: e.target.value })} maxLength={256} />
            </label>
            <label>
              <span className="wizard-label">Company</span>
              <input value={draft.employer} onChange={(e) => set({ employer: e.target.value })} maxLength={256} />
            </label>
            <label>
              <span className="wizard-label">From</span>
              <input type="month" value={draft.start} onChange={(e) => set({ start: e.target.value })} />
            </label>
            <label>
              <span className="wizard-label">To</span>
              <input
                type="month"
                value={draft.current ? '' : draft.end}
                disabled={draft.current}
                onChange={(e) => set({ end: e.target.value })}
              />
            </label>
            <label className="wizard-check wide">
              <input type="checkbox" checked={draft.current} onChange={(e) => set({ current: e.target.checked })} />
              I work here now
            </label>
          </div>
          <div className="wizard-add-actions">
            {entries.length > 0 && (
              <button
                type="button"
                className="secondary small"
                onClick={() => {
                  setAdding(false)
                  setDraft(EMPTY)
                  setError(null)
                }}
              >
                Cancel
              </button>
            )}
            <button type="button" className="small" onClick={add}>
              Add to the list
            </button>
          </div>
        </fieldset>
      ) : (
        <button type="button" className="secondary wizard-add-open" onClick={() => setAdding(true)}>
          <Plus size={16} aria-hidden="true" /> Add a position
        </button>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <div className="wizard-actions">
        <button type="button" className="secondary" onClick={onBack} disabled={busy}>
          Back
        </button>
        <button type="submit" disabled={busy}>
          {busy ? 'Setting up…' : empty ? 'Skip for now and finish' : 'Finish'}
        </button>
      </div>
    </form>
  )
}
