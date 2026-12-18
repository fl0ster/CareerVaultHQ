import { useEffect, useRef, useState } from 'react'
import { Check, Pencil, RefreshCw, X } from 'lucide-react'
import { describeError, isInProgress } from '../cv/api.ts'
import { useLlm, useLlmStatus } from '../llm/store.ts'
import {
  type Application,
  type ApplicationEvent,
  type PlannedRound,
  applicationsApi,
  isFinalStatus,
} from '../applications/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import '../shell/skeleton.css'
import { ROUND_TYPES } from './interviewRounds.ts'
import PrepBoard from './PrepBoard.tsx'
import PrepMarkdown from './PrepMarkdown.tsx'
import { parsePrepSheet } from './prepSheetModel.ts'

type Props = {
  application: Application
  event: ApplicationEvent | PlannedRound
  /** The round is held: its sheet (if any) is shown, no new one is made. */
  held: boolean
  onChange: (updated: Application) => void
}

/**
 * The prep sheet of an interview round, the body of its Prepare view: questions the
 * interviewers will ask about the lines of the CV that was sent, the posting's requirements the
 * record does not cover (and how to answer honestly), likely questions answered from journal
 * notes, and three questions to ask them. Made by the worker once the round's type is set: by
 * itself when the round has none yet, and after that only when the user asks, so nothing they
 * have is ever replaced. The result is the user's to edit.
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
  const model = sheet?.text ? parsePrepSheet(sheet.text) : null

  // Opening a round that never had a sheet asks for one. A sheet that failed is the user's to
  // try again: every attempt costs money.
  const llmStatus = useLlmStatus()
  const cvPending = application.cv != null && isInProgress(application.cv)
  const missing = !sheet && !held && roundType !== '' && !isFinalStatus(application.status)
  const ask = missing && !cvPending && llmStatus?.available === true
  const asked = useRef(false)
  useEffect(() => {
    if (!ask || asked.current) return
    asked.current = true
    applicationsApi
      .makePrepSheet(application.id, event.id, { ifMissing: true })
      .then(onChange)
      .catch((e) => setError(describeError(e)))
  }, [ask, application.id, event.id, onChange])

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
    // With no sheet on screen there is none to replace: one made meanwhile stays.
    void run(() => applicationsApi.makePrepSheet(application.id, event.id, { ifMissing: !sheet }))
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
    if (queued || (missing && !error && llmStatus?.available !== false)) {
      return (
        <div className="prep-start" role="status">
          <MagpieSays>
            {cvPending && !queued
              ? `I’ll prepare your ${roundType} round as soon as the CV for this role is ready.`
              : `I’m preparing your ${roundType} round from your CV for this role, the job posting and your journal. You can leave this page meanwhile.`}
          </MagpieSays>
          <div className="prep-cols prep-skeleton" aria-hidden="true">
            <div>
              <span className="skeleton" />
              <span className="skeleton" />
              <span className="skeleton" />
            </div>
            <div>
              <span className="skeleton" />
              <span className="skeleton" />
            </div>
          </div>
        </div>
      )
    }
    return (
      <div className="prep-start">
        <MagpieSays>
          {roundType
            ? `I can prepare your ${roundType} round from your CV for this role, the job posting and your journal: what they’ll ask, what to watch out for and what to ask them.`
            : 'What kind of round is it? The questions depend on it. Once you set the type, I’ll prepare it from your CV for this role, the job posting and your journal.'}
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
        {roundType && (
          <div>
            <button type="button" onClick={make} disabled={busy || !llm.available} title={llm.message ?? undefined}>
              {failed || error ? 'Try again' : 'Make the prep sheet'}
            </button>
          </div>
        )}
        {!llm.available && <p className="muted">{llm.message}</p>}
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  return (
    <div className="prep-sheet">
      <div className="prep-sheet-bar">
        <span className="prep-sheet-meta muted">
          {madeFor && `Made for the ${madeFor} round`}
          {sheet?.generated_at &&
            ` on ${new Date(sheet.generated_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`}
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
      ) : model ? (
        <PrepBoard application={application} sheet={sheet!} model={model} />
      ) : (
        <PrepMarkdown text={text} />
      )}
      {error && <p className="error">{error}</p>}
    </div>
  )
}
