import { ArrowLeft, Check, Pencil, ShieldAlert, ShieldCheck, Sparkles, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import '../jobs/jobs.css'
import { pageHref } from '../shell/nav.ts'
import { journalApi, type JournalMonth, type JournalNote, WORK_HISTORY_CHANGED, type WorkHistoryEntry } from './api.ts'
import { setJournal, useJournal } from './queries.ts'
import JournalComposer from './JournalComposer.tsx'
import { shortReason, useLlmStatus } from '../llm/store.ts'
import EmptyState from '../mascot/EmptyState.tsx'
import ErrorState from '../mascot/ErrorState.tsx'

/** How often the view checks on a refresh running on the worker, in ms. */
const POLL_INTERVAL = 2_000

const monthTitle = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'long', year: 'numeric' })

const dayLabel = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })

const monthOf = (iso: string) => `${iso.slice(0, 7)}-01`

function Pills({ names, label }: { names: string[]; label: string }) {
  if (names.length === 0) return null
  return (
    <ul className="job-tech journal-tech" aria-label={label}>
      {names.map((name) => (
        <li key={name} className="badge job-tech-pill">
          {name}
        </li>
      ))}
    </ul>
  )
}

/** One raw note, editable in place; `focused` marks the note a link opened the journal at. */
function Note({
  roleId,
  note,
  focused,
  onChanged,
}: {
  roleId: number
  note: JournalNote
  focused: boolean
  onChanged: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [body, setBody] = useState(note.body)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await action()
      setEditing(false)
      onChanged()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <li id={`journal-note-${note.id}`} className={`journal-note${focused ? ' focused' : ''}`}>
      <div className="journal-note-head">
        <time dateTime={note.logged_on}>{dayLabel(note.logged_on)}</time>
        {!editing && (
          <span className="journal-note-actions">
            <button
              type="button"
              className="journal-icon-button"
              onClick={() => {
                setBody(note.body)
                setEditing(true)
              }}
              aria-label="Edit note"
              title="Edit"
            >
              <Pencil size={13} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="journal-icon-button danger"
              disabled={busy}
              onClick={() => {
                if (window.confirm('Delete this note? Its month will be summarised again without it.'))
                  void run(() => journalApi.remove(roleId, note.id))
              }}
              aria-label="Delete note"
              title="Delete"
            >
              <Trash2 size={13} aria-hidden="true" />
            </button>
          </span>
        )}
      </div>
      {editing ? (
        <div className="journal-note-edit">
          <textarea rows={3} value={body} onChange={(e) => setBody(e.target.value)} maxLength={10000} />
          <span className="journal-note-actions">
            <button
              type="button"
              className="small"
              disabled={busy || !body.trim() || body.trim() === note.body}
              onClick={() => void run(() => journalApi.update(roleId, note.id, { body: body.trim() }))}
            >
              <Check size={14} aria-hidden="true" /> Save
            </button>
            <button type="button" className="secondary small" disabled={busy} onClick={() => setEditing(false)}>
              <X size={14} aria-hidden="true" /> Cancel
            </button>
          </span>
        </div>
      ) : (
        <p className="journal-note-body">{note.body}</p>
      )}
      {error && <p className="error">{error}</p>}
    </li>
  )
}

/** A month: the polished log on top, the raw notes it was built from below. */
function Month({
  roleId,
  month,
  notes,
  refreshing,
  focusNoteId,
  onChanged,
}: {
  roleId: number
  month: JournalMonth
  notes: JournalNote[]
  refreshing: boolean
  focusNoteId: number | null
  onChanged: () => void
}) {
  const holdsFocus = notes.some((n) => n.id === focusNoteId)
  return (
    <section className="journal-month" aria-labelledby={`journal-month-${month.month}`}>
      <h3 id={`journal-month-${month.month}`}>{monthTitle(month.month)}</h3>
      <div className="journal-summary">
        {month.summary ? (
          <>
            <p>{month.summary}</p>
            {month.accomplishments.length > 0 && (
              <ul className="journal-accomplishments">
                {month.accomplishments.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            )}
            <Pills names={month.tech} label={`Technologies in ${monthTitle(month.month)}`} />
            {month.stale && !refreshing && <p className="journal-hint muted">Notes changed since this summary.</p>}
            {month.failed && (
              <p className="journal-hint muted">
                <ShieldAlert size={13} aria-hidden="true" /> The summary of your latest notes did not pass the
                truthfulness check, so the previous one is kept. It will be tried again once you add or edit a note
                this month.
              </p>
            )}
          </>
        ) : month.failed ? (
          <p className="journal-hint muted">
            <ShieldAlert size={13} aria-hidden="true" /> No summary of these notes passed the truthfulness check. It
            will be tried again once you add or edit a note this month.
          </p>
        ) : (
          <p className="muted">{refreshing ? 'Summarising…' : 'Not summarised yet.'}</p>
        )}
      </div>
      <details className="journal-notes" open={!month.summary || holdsFocus}>
        <summary>
          Your notes <span className="muted">({notes.length})</span>
        </summary>
        <ul>
          {notes.map((note) => (
            <Note key={note.id} roleId={roleId} note={note} focused={note.id === focusNoteId} onChanged={onChanged} />
          ))}
        </ul>
      </details>
    </section>
  )
}

/**
 * The work journal of a position: the notes logged on it (kept as written) and the truthful,
 * polished monthly log and description the LLM builds from them. Whatever is out of date is
 * regenerated on the worker when the journal is opened.
 */
export default function JournalView({
  role,
  focusNoteId = null,
  onBack,
}: {
  role: WorkHistoryEntry
  /** A note to scroll to and highlight (cited by an interview prep sheet). */
  focusNoteId?: number | null
  onBack: () => void
}) {
  const roleId = role.id
  // Shown from the cache straight away (e.g. the Employment card's copy), reloaded on entry and
  // after changes, and polled while the worker is regenerating the summaries.
  const query = useJournal(roleId, POLL_INTERVAL)
  const journal = query.data ?? null
  /** Asking the worker to regenerate the journal failed. */
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const error = query.error?.message ?? refreshError
  const refreshing = journal?.refreshing ?? false

  // Whether the LLM can summarise: unknown (null) until its status loads. Notes are logged
  // and edited either way; the summaries wait until AI features are available again.
  const llmStatus = useLlmStatus()
  const llmReady = llmStatus?.available ?? null
  const paused = llmStatus && !llmStatus.available ? shortReason(llmStatus) : null

  // Reads the journal as stored and, when something is out of date and the LLM is available,
  // asks the worker to regenerate it (lazily: on opening, after a change and once the LLM is
  // back, never from the polling, so a refresh that leaves things stale is not retried in a
  // loop). Joins a load already running instead of starting another.
  const load = () =>
    query.refetch({ cancelRefetch: false }).then(({ data: current }) => {
      if (!current || !llmReady || !current.stale || current.refreshing) return
      return journalApi.refresh(roleId).then(
        (fresh) => {
          setJournal(roleId, fresh)
          setRefreshError(null)
        },
        (err: Error) => setRefreshError(err.message),
      )
    })

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- on opening and once the LLM's availability is known or changes
  }, [roleId, llmReady])

  // A refresh finished: the role's description and the menu counts may have changed.
  const wasRefreshing = useRef(false)
  useEffect(() => {
    if (wasRefreshing.current && !refreshing) window.dispatchEvent(new Event(WORK_HISTORY_CHANGED))
    wasRefreshing.current = refreshing
  }, [refreshing])

  // Opened at a note (a prep sheet's citation): bring it into view once it is on the page.
  const hasFocusNote = journal?.entries.some((n) => n.id === focusNoteId) ?? false
  useEffect(() => {
    if (!hasFocusNote) return
    document.getElementById(`journal-note-${focusNoteId}`)?.scrollIntoView({ block: 'center' })
  }, [hasFocusNote, focusNoteId])

  const overrides = [journal?.context_overridden && 'description', journal?.tech_overridden && 'technologies'].filter(
    Boolean,
  )
  const notesOf = (month: string) => journal?.entries.filter((n) => monthOf(n.logged_on) === month) ?? []
  const period = `${new Date(`${role.date_start}T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })} – ${
    role.date_end
      ? new Date(`${role.date_end}T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
      : 'present'
  }`

  return (
    <article className="detail-view journal-view" aria-labelledby={`journal-${roleId}`}>
      <button type="button" className="secondary small detail-back" onClick={onBack}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to employment
      </button>

      <div className="detail-card journal-card">
        <header className="journal-head">
          <h2 id={`journal-${roleId}`}>{role.role}</h2>
          <p className="muted">
            {role.employer} · {period}
          </p>
        </header>

        <JournalComposer role={role} onSaved={() => void load()} />

        <ErrorState
          errors={error && `Could not load the journal: ${error}`}
          onRetry={() => {
            setRefreshError(null)
            void load()
          }}
          variant={journal ? 'inline' : 'page'}
        />
        {paused && journal?.stale && <p className="journal-hint muted">Summaries wait for new notes: {paused}.</p>}
        {refreshing && (
          <p className="journal-progress" role="status">
            <span className="spinner" aria-hidden="true" /> Summarising your notes…
          </p>
        )}
        {journal && journal.warnings.length > 0 && (
          <ul className="journal-warnings" role="status">
            {journal.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}

        {journal?.context_failed && !refreshing && journal.warnings.length === 0 && (
          <p className="journal-hint muted">
            <ShieldAlert size={13} aria-hidden="true" /> No role description could be built from these
            notes{journal.journal_context ? ', so the previous one is kept' : ''}. It will be tried again
            once your notes change.
          </p>
        )}

        {journal && journal.entries.length === 0 && (
          <EmptyState className="journal-empty">
            No notes yet. Log what you work on as often as you like; each month is turned into a polished, truthful
            career log, and those into this role's description for your CVs.
          </EmptyState>
        )}

        {journal && (journal.journal_context || journal.journal_tech.length > 0) && (
          <section className="journal-context" aria-labelledby={`journal-context-${roleId}`}>
            <h3 id={`journal-context-${roleId}`}>
              <Sparkles size={14} aria-hidden="true" /> Role description from your journal
            </h3>
            {journal.journal_context && <p>{journal.journal_context}</p>}
            <Pills names={journal.journal_tech} label="Technologies from your journal" />
            <p className="journal-hint muted">
              <ShieldCheck size={13} aria-hidden="true" /> Built only from your notes and checked against them.{' '}
              {overrides.length > 0 ? (
                <>
                  Overridden by your own {overrides.join(' and ')} in{' '}
                  <a href={pageHref('work-history', roleId)}>My Career</a>; clear it there to use the journal's version.
                </>
              ) : (
                'Used for your CVs and work history while you have not written your own.'
              )}
            </p>
          </section>
        )}

        {journal?.months.map((month) => (
          <Month
            key={month.month}
            roleId={roleId}
            month={month}
            notes={notesOf(month.month)}
            refreshing={refreshing}
            focusNoteId={focusNoteId}
            onChanged={() => void load()}
          />
        ))}
      </div>
    </article>
  )
}
