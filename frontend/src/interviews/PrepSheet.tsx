import { useState } from 'react'
import { Check, Pencil, RefreshCw, X } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { useLlm } from '../llm/store.ts'
import { type Application, type ApplicationEvent, type PlannedRound, applicationsApi } from '../applications/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import { ROUND_TYPES } from './interviewRounds.ts'
import PrepMarkdown from './PrepMarkdown.tsx'

type Props = {
  application: Application
  event: ApplicationEvent | PlannedRound
  /** The round is held: its sheet (if any) is shown, no new one is made. */
  held: boolean
  onChange: (updated: Application) => void
}

/** What a sheet holds, shown before the first one is made. */
const CONTENTS = [
  "the lines of the CV you sent that they'll probe, one question each",
  "what the posting asks for that your record doesn't cover, and how to answer honestly",
  'likely questions, answered from your journal notes',
  'three questions to ask them',
]

/**
 * The prep sheet of an interview round, the body of its Prepare view: questions the
 * interviewers will ask about the lines of the CV that was sent, the posting's requirements the
 * record does not cover (and how to answer honestly), likely questions answered from journal
 * notes, and three questions to ask them. Made by the worker on request, only once the round's
 * type is set; the result is the user's to edit.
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

  const queued = sheet?.status === 'queued'
  const failed = sheet?.status === 'failed'
  const text = sheet?.text ?? null
  const madeFor = sheet?.round_type ?? null
  const typeChanged = text != null && madeFor != null && roundType !== '' && madeFor !== roundType
  const listId = `prep-round-types-${event.id}`

  if (!text) {
    if (held) return <p className="muted">No prep sheet was made for this round.</p>
    return (
      <div className="prep-start">
        <MagpieSays>
          <p>
            {roundType
              ? `For this ${roundType} round I can prepare a sheet from the CV you sent, your journal and the posting:`
              : 'Set the round type first: the questions depend on it. Then I can prepare a sheet with:'}
          </p>
          <ul className="prep-start-list">
            {CONTENTS.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </MagpieSays>
        {!roundType && (
          <div className="prep-type-row">
            <input
              type="text"
              value={typeDraft}
              onChange={(e) => setTypeDraft(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && setType()}
              list={listId}
              placeholder="Round type, e.g. Technical"
              aria-label="Round type"
              maxLength={128}
              disabled={busy}
            />
            <datalist id={listId}>
              {ROUND_TYPES.map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
            <button type="button" className="secondary" onClick={setType} disabled={busy || !typeDraft.trim()}>
              Set type
            </button>
          </div>
        )}
        {failed && <p className="error">Could not make the prep sheet{sheet?.error ? ` (${sheet.error})` : ''}.</p>}
        {queued ? (
          <p className="prep-start-lead" role="status">
            <span className="spinner" aria-hidden="true" /> Preparing your {roundType} round…
          </p>
        ) : (
          <div>
            <button
              type="button"
              onClick={make}
              disabled={busy || !roundType || !llm.available}
              title={!roundType ? 'Set the round type first' : (llm.message ?? undefined)}
            >
              {failed ? 'Try again' : 'Make the prep sheet'}
            </button>
          </div>
        )}
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  return (
    <div className="prep-sheet">
      <div className="prep-sheet-bar">
        <span className="prep-sheet-meta muted">
          {madeFor && `Made for the ${madeFor} round`}
          {sheet?.edited && ' · edited'}
        </span>
        <span className="prep-sheet-actions">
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
              {!held && (
                <button
                  type="button"
                  className="secondary small"
                  onClick={make}
                  disabled={busy || !llm.available || !roundType}
                  title={llm.message ?? undefined}
                >
                  <RefreshCw size={13} aria-hidden="true" className={busy ? 'spin' : undefined} /> Regenerate
                </button>
              )}
            </>
          )}
        </span>
      </div>
      {typeChanged && !queued && !held && (
        <p className="prep-sheet-hint muted">This round is now {roundType}: regenerate for questions that fit it.</p>
      )}
      {failed && (
        <p className="error">Could not make a new prep sheet{sheet?.error ? ` (${sheet.error})` : ''}; this is the last one.</p>
      )}
      {editing ? (
        <textarea
          className="prep-sheet-edit"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          rows={24}
          disabled={busy}
          aria-label="Prep sheet (Markdown)"
        />
      ) : (
        <PrepMarkdown text={text} />
      )}
      {error && <p className="error">{error}</p>}
    </div>
  )
}
