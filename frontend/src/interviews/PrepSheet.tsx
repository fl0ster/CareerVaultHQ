import { useState } from 'react'
import { Check, ClipboardList, Pencil, RefreshCw, Sparkles, X } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { useLlm } from '../llm/store.ts'
import { type Application, type ApplicationEvent, type PlannedRound, applicationsApi } from '../applications/api.ts'
import { ROUND_TYPES } from './interviewRounds.ts'
import PrepMarkdown from './PrepMarkdown.tsx'

type Props = {
  application: Application
  event: ApplicationEvent | PlannedRound
  /** The round is held: its sheet (if any) is shown, no new one is made. */
  held: boolean
  onChange: (updated: Application) => void
}

/**
 * The prep sheet of an interview round, under its notes: questions the interviewers will ask
 * about the lines of the CV that was sent, the posting's requirements the record does not cover
 * (and how to answer honestly), likely questions answered from journal notes, and three
 * questions to ask them. Made by the worker on request, only once the round's type is set; the
 * result is the user's to edit.
 */
export default function PrepSheet({ application, event, held, onChange }: Props) {
  const sheet = event.prep_sheet
  const roundType = event.title.trim()
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [typeDraft, setTypeDraft] = useState('')

  const run = async (fn: () => Promise<Application>) => {
    setBusy(true)
    setError(null)
    try {
      onChange(await fn())
      return true
    } catch (e) {
      setError(describeError(e))
      return false
    } finally {
      setBusy(false)
    }
  }

  const make = () => {
    if (sheet?.edited && !window.confirm('Replace your edited prep sheet with a new one?')) return
    void run(() => applicationsApi.makePrepSheet(application.id, event.id))
  }
  const setType = () => {
    const title = typeDraft.trim()
    if (title) void run(() => applicationsApi.updateEvent(application.id, event.id, { title }))
  }
  const save = () =>
    void run(() => applicationsApi.updateEvent(application.id, event.id, { prep_sheet_text: draft })).then(
      (ok) => ok && setEditing(false),
    )

  if (held && !sheet?.text) return null

  const queued = sheet?.status === 'queued'
  const text = sheet?.text ?? null
  const madeFor = sheet?.round_type ?? null
  const typeChanged = text != null && madeFor != null && roundType !== '' && madeFor !== roundType
  const listId = `prep-round-types-${event.id}`

  // No round type yet: nothing to tailor the questions to, so no sheet.
  if (!roundType && !text) {
    return (
      <div className="prep-sheet prep-sheet-empty">
        <p className="prep-sheet-lead muted">
          <ClipboardList size={14} aria-hidden="true" /> Set the round type to get a prep sheet for it.
        </p>
        <div className="prep-type-row">
          <input
            type="text"
            value={typeDraft}
            onChange={(e) => setTypeDraft(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && setType()}
            list={listId}
            placeholder="e.g. Technical"
            aria-label={`Type of round at ${application.job.company ?? 'this company'}`}
            maxLength={128}
            disabled={busy}
          />
          <datalist id={listId}>
            {ROUND_TYPES.map((t) => (
              <option key={t} value={t} />
            ))}
          </datalist>
          <button type="button" className="secondary small" onClick={setType} disabled={busy || !typeDraft.trim()}>
            Set type
          </button>
          <button
            type="button"
            className="small"
            disabled
            title="Set the round type first (e.g. Technical)"
            aria-describedby={`${listId}-why`}
          >
            <Sparkles size={13} aria-hidden="true" /> Prep sheet
          </button>
          <span id={`${listId}-why`} className="sr-only">
            Set the round type first
          </span>
        </div>
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  const makeButton = (label: string) => (
    <button
      type="button"
      className="secondary small"
      onClick={make}
      disabled={busy || queued || !llm.available || held || !roundType}
      title={llm.message ?? undefined}
    >
      <RefreshCw size={13} aria-hidden="true" className={busy || queued ? 'spin' : undefined} />
      {label}
    </button>
  )

  if (!text) {
    return (
      <div className="prep-sheet prep-sheet-empty">
        {queued ? (
          <p className="prep-sheet-lead" role="status">
            <span className="spinner" aria-hidden="true" /> Preparing your {roundType} round…
          </p>
        ) : (
          <>
            <p className="prep-sheet-lead muted">
              <ClipboardList size={14} aria-hidden="true" /> Questions for this {roundType} round from the CV you sent,
              your journal and the posting.
            </p>
            {sheet?.status === 'failed' && (
              <p className="error">Could not make the prep sheet{sheet.error ? ` (${sheet.error})` : ''}.</p>
            )}
            <div className="prep-type-row">
              <button
                type="button"
                className="small"
                onClick={make}
                disabled={busy || !llm.available}
                title={llm.message ?? undefined}
              >
                <Sparkles size={13} aria-hidden="true" /> {sheet?.status === 'failed' ? 'Try again' : 'Prep sheet'}
              </button>
            </div>
          </>
        )}
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  return (
    <details className="prep-sheet" open>
      <summary className="prep-sheet-head">
        <span className="prep-sheet-title">
          <ClipboardList size={14} aria-hidden="true" /> Prep sheet
          {madeFor && <span className="muted"> · {madeFor}</span>}
          {sheet?.edited && <span className="muted"> · edited</span>}
        </span>
      </summary>
      <div className="prep-sheet-actions">
        {queued ? (
          <span className="muted" role="status">
            <span className="spinner" aria-hidden="true" /> Making a new one…
          </span>
        ) : editing ? (
          <>
            <button type="button" className="small" onClick={save} disabled={busy}>
              <Check size={13} aria-hidden="true" /> Save
            </button>
            <button type="button" className="secondary small" onClick={() => setEditing(false)} disabled={busy}>
              <X size={13} aria-hidden="true" /> Cancel
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className="secondary small"
              onClick={() => {
                setDraft(text)
                setEditing(true)
              }}
            >
              <Pencil size={13} aria-hidden="true" /> Edit
            </button>
            {!held && makeButton('Regenerate')}
          </>
        )}
      </div>
      {typeChanged && !queued && !held && (
        <p className="prep-sheet-hint muted">Made for a {madeFor} round; this round is now {roundType}.</p>
      )}
      {sheet?.status === 'failed' && (
        <p className="error">Could not make a new prep sheet{sheet.error ? ` (${sheet.error})` : ''}; this is the last one.</p>
      )}
      {editing ? (
        <textarea
          className="prep-sheet-edit"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          rows={16}
          disabled={busy}
          aria-label="Prep sheet (Markdown)"
        />
      ) : (
        <div className="prep-sheet-body">
          <PrepMarkdown text={text} />
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </details>
  )
}
