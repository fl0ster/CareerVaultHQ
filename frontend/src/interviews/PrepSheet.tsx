import { useEffect, useRef, useState } from 'react'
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
  /** A new sheet was just asked for: this one can't be edited any more. */
  locked: boolean
  /** Told of every edit being stored. */
  trackSave: <T>(save: Promise<T>) => Promise<T>
  onChange: (updated: Application) => void
}

/**
 * The prep sheet of an interview round, the body of its Prepare view: questions the
 * interviewers will ask about the lines of the CV that was sent, the posting's requirements the
 * record does not cover (and how to answer honestly), likely questions answered from journal
 * notes, and three questions to ask them. Made by the worker once the round's type is set: by
 * itself when the round has none yet, and after that only when the user asks (RegeneratePrep).
 */
export default function PrepSheet({ application, event, held, locked, trackSave, onChange }: Props) {
  const sheet = event.prep_sheet
  const roundType = event.title.trim()
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [typeDraft, setTypeDraft] = useState('')
  const model = sheet?.text ? parsePrepSheet(sheet.text) : null

  // Opening a round that never had a sheet asks for one, and one whose sheet does not say what to
  // watch out for asks for that part (the server does so once). A sheet that failed is the user's to
  // try again: every attempt costs money.
  const llmStatus = useLlmStatus()
  const cvPending = application.cv != null && isInProgress(application.cv)
  const open = !held && roundType !== '' && !isFinalStatus(application.status)
  const missing = !sheet && open
  const incomplete = open && sheet?.status === 'done' && model != null && !model.watchOut
  const ask = (missing || incomplete) && !cvPending && llmStatus?.available === true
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
    } catch (e) {
      setError(describeError(e))
    } finally {
      setBusy(false)
    }
  }

  const make = () => {
    // With no sheet on screen there is none to replace: one made meanwhile stays.
    void run(() => applicationsApi.makePrepSheet(application.id, event.id, { ifMissing: !sheet }))
  }
  const setType = () => {
    const title = typeDraft.trim()
    if (title) void run(() => applicationsApi.updateEvent(application.id, event.id, { title }))
  }

  const queued = sheet?.status === 'queued'
  const replacing = locked || sheet?.replacing === true
  const failed = sheet?.status === 'failed'
  const text = sheet?.text ?? null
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
    // Dimmed and out of reach while a new one is made: edits would be lost with it.
    <div className="prep-sheet" inert={replacing} aria-busy={replacing}>
      {failed && (
        <p className="error">Could not make a new prep sheet{sheet?.error ? ` (${sheet.error})` : ''}; this is the last one.</p>
      )}
      {model ? (
        <PrepBoard
          // A new sheet starts over: none of the edits to the last one are left.
          key={sheet!.generated_at}
          sheet={sheet!}
          model={model}
          locked={replacing}
          onSaveAnswer={(question, answer) =>
            trackSave(applicationsApi.savePrepAnswer(application.id, event.id, question, answer).then(onChange))
          }
          onSaveQuestion={(question, wording) =>
            trackSave(applicationsApi.savePrepQuestion(application.id, event.id, question, wording).then(onChange))
          }
          onSaveOwn={(question) =>
            trackSave(applicationsApi.saveOwnQuestion(application.id, event.id, question).then(onChange))
          }
        />
      ) : (
        <PrepMarkdown text={text} />
      )}
    </div>
  )
}
