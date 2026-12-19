import { type ReactNode, useId, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { splitTech } from '../cv/pipeline.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import EditableText from '../shell/EditableText.tsx'
import SaveSlide, { type Revert, SaveAnnouncement } from '../shell/SaveSlide.tsx'
import { type SaveState, useSaveState } from '../shell/useSaveState.ts'
import type { EntryKind, WorkHistoryEntry, WorkHistoryInput } from './api.ts'
import { draftError, toDraft, toInput, withKind } from './draft.ts'
import { KIND_ORDER, KINDS } from './kinds.ts'

/*
 * The fields of an open career entry. Each is edited where it stands and saves by itself on
 * leaving it, sending only what it changes; its title shows the save (shell/SaveSlide).
 */

type FieldProps = {
  entry: WorkHistoryEntry
  /** The entry is being filled in from its application: nothing can be changed. */
  locked: boolean
  onSave: (changes: Partial<WorkHistoryInput>) => Promise<unknown>
}

function SaveError({ error }: { error: string | null }) {
  if (!error) return null
  return (
    <p className="error" role="alert">
      Not saved: {error}
    </p>
  )
}

/** A fact beside the sheet: its title, which shows its saves, over its value. */
function Fact({
  title,
  state,
  revert,
  children,
}: {
  title: string
  state: SaveState
  revert?: Revert
  children: ReactNode
}) {
  return (
    <section className="app-section wh-fact" aria-label={title}>
      <h3>
        <SaveSlide state={state} revert={revert}>
          {title}
        </SaveSlide>
      </h3>
      <SaveAnnouncement state={state} />
      {children}
    </section>
  )
}

/** The role, degree or certificate name: the heading of the page. */
export function RoleTitle({ entry, locked, onSave, id }: FieldProps & { id: string }) {
  const { state, track } = useSaveState()
  const { title } = KINDS[entry.kind]
  return (
    <div className="wh-role">
      <h2 id={id}>
        <SaveSlide state={state}>
          <EditableText
            value={entry.role}
            label={title}
            placeholder={title}
            singleLine
            disabled={locked}
            onSave={(role) => track(onSave({ role }))}
            // It can't do without one: the name it had comes back.
            onEmpty={() => {}}
          >
            {(text) => text}
          </EditableText>
        </SaveSlide>
      </h2>
      <SaveAnnouncement state={state} />
    </div>
  )
}

/** The employer, institution or issuer. A role that continues `previous` is at its employer. */
export function OrganisationField({ entry, previous, locked, onSave }: FieldProps & { previous?: WorkHistoryEntry }) {
  const { state, track } = useSaveState()
  const info = KINDS[entry.kind]
  return (
    <Fact title={info.organisation} state={state}>
      {previous ? (
        <p className="wh-fact-text" title={`The employer of ${previous.role}, which this role continues`}>
          {entry.employer}
        </p>
      ) : (
        <EditableText
          className="wh-fact-text"
          value={entry.employer}
          label={info.organisation}
          placeholder={`Add the ${info.organisation.toLowerCase()}`}
          singleLine
          disabled={locked}
          onSave={(employer) => track(onSave({ employer }))}
          onEmpty={info.organisationRequired ? () => {} : undefined}
        >
          {(text) => text}
        </EditableText>
      )}
    </Fact>
  )
}

export function LocationField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  return (
    <Fact title="Location" state={state}>
      <EditableText
        className="wh-fact-text"
        value={entry.location ?? ''}
        label="Location"
        placeholder="Add a location"
        singleLine
        disabled={locked}
        onSave={(location) => track(onSave({ location: location || null }))}
      >
        {(text) => text}
      </EditableText>
    </Fact>
  )
}

/** Start, end and "Current position", saved together: while the end is before the start nothing
 * is, so that both can be moved one after the other. */
export function DatesField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  const [stored, setStored] = useState({ start: entry.date_start, end: entry.date_end })
  const [start, setStart] = useState(entry.date_start)
  const [end, setEnd] = useState(entry.date_end ?? '')
  const [current, setCurrent] = useState(entry.date_end === null)
  const [error, setError] = useState<string | null>(null)
  const info = KINDS[entry.kind]

  // Stored dates changed (saved here, or ended by a later role): each shows as it is now.
  if (entry.date_start !== stored.start || entry.date_end !== stored.end) {
    setStored({ start: entry.date_start, end: entry.date_end })
    if (entry.date_start !== stored.start) setStart(entry.date_start)
    if (entry.date_end !== stored.end && entry.date_end !== null) {
      setEnd(entry.date_end)
      setCurrent(false)
    }
  }

  const save = (isCurrent: boolean) => {
    // A cleared date goes back to the stored one: no end date is what the checkbox is for.
    const date_start = start || entry.date_start
    const date_end = isCurrent ? null : end || entry.date_end
    setStart(date_start)
    if (date_end) setEnd(date_end)
    const invalid = draftError({ date_start, date_end: date_end ?? '', current: isCurrent })
    setError(invalid)
    if (invalid || (date_start === entry.date_start && date_end === entry.date_end)) return
    track(onSave({ date_start, date_end })).catch((e) => setError(describeError(e)))
  }

  return (
    <Fact title={entry.kind === 'certificate' && current ? 'Date' : 'Dates'} state={state}>
      <div className="wh-dates">
        <label>
          <span>{entry.kind === 'certificate' && current ? 'Issued' : 'Start'}</span>
          <input
            type="date"
            value={start}
            disabled={locked}
            onChange={(e) => setStart(e.target.value)}
            onBlur={() => save(current)}
          />
        </label>
        {!current && (
          <label>
            <span>End</span>
            <input
              type="date"
              value={end}
              disabled={locked}
              onChange={(e) => setEnd(e.target.value)}
              onBlur={() => save(false)}
            />
          </label>
        )}
        <label className="wh-fact-check">
          <input
            type="checkbox"
            checked={current}
            disabled={locked}
            onChange={(e) => {
              setCurrent(e.target.checked)
              save(e.target.checked)
            }}
          />
          <span>{info.openEnded}</span>
        </label>
      </div>
      <SaveError error={error} />
    </Fact>
  )
}

/** The skills as one comma-separated text: the user's own, else those from the work journal,
 * which a dot by the title brings back. */
export function TechField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  // Reverting starts the editor over, without what it may still hold unsaved.
  const [resets, setResets] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const journal = entry.journal_tech
  const own = entry.tech.length > 0

  const save = (tech: string[]) => {
    setError(null)
    return track(onSave({ tech }))
  }

  return (
    <Fact
      title="Skills"
      state={state}
      revert={{
        edited: own && journal.length > 0,
        onRevert: () =>
          void save([]).then(
            () => setResets((n) => n + 1),
            (e) => setError(describeError(e)),
          ),
        label: 'Edited by you. Revert to the skills from your work journal',
        disabled: locked,
      }}
    >
      <EditableText
        key={resets}
        className="wh-fact-text"
        value={(own ? entry.tech : journal).join(', ')}
        fallback={journal.join(', ')}
        label="Skills, separated by commas"
        placeholder="Excel, project planning, Python…"
        singleLine
        disabled={locked}
        onSave={(text) => {
          const list = splitTech(text)
          // Exactly the journal's are no edit at all.
          return save(list.join() === journal.join() ? [] : list)
        }}
      >
        {(text) => text}
      </EditableText>
      {!own && journal.length > 0 && <p className="muted wh-fact-hint">From your work journal</p>}
      <SaveError error={error} />
    </Fact>
  )
}

/** Whether the entry is kept off generated CVs. */
export function OffCvField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  const [picked, setPicked] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)

  const save = (exclude_from_cv: boolean) => {
    setPicked(exclude_from_cv)
    setError(null)
    track(onSave({ exclude_from_cv }))
      .catch((e) => setError(describeError(e)))
      .finally(() => setPicked(null))
  }

  return (
    <Fact title="CV" state={state}>
      <label className="wh-fact-check">
        <input
          type="checkbox"
          checked={picked ?? entry.exclude_from_cv}
          disabled={locked || picked !== null}
          onChange={(e) => save(e.target.checked)}
        />
        <span>
          Keep out of CV
          <small>Never listed on a generated CV. It still counts toward job scoring and the skills match.</small>
        </span>
      </label>
      <SaveError error={error} />
    </Fact>
  )
}

/** Job, education or certificate, as a pill in its colour. A job stays one; the others can be changed. */
export function KindField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  const [error, setError] = useState<string | null>(null)
  const { icon: Icon, label } = KINDS[entry.kind]

  const save = (kind: EntryKind) => {
    const lost =
      kind === 'job'
        ? 'A job can’t be turned back into education or a certificate.'
        : entry.location && !KINDS[kind].showLocation
          ? `A ${KINDS[kind].noun} has no location: “${entry.location}” will be removed.`
          : null
    if (lost && !window.confirm(`Change the type to ${KINDS[kind].label}?\n\n${lost}`)) return
    setError(null)
    track(onSave(toInput(withKind(toDraft(entry), kind)))).catch((e) => setError(describeError(e)))
  }

  return (
    <Fact title="Type" state={state}>
      <span className="wh-kind-badge wh-kind-fact">
        <Icon size={14} aria-hidden="true" />
        {entry.kind === 'job' ? (
          label
        ) : (
          <>
            <select
              aria-label="Type of entry"
              value={entry.kind}
              disabled={locked}
              onChange={(e) => save(e.target.value as EntryKind)}
            >
              {KIND_ORDER.map((kind) => (
                <option key={kind} value={kind}>
                  {KINDS[kind].label}
                </option>
              ))}
            </select>
            <ChevronDown size={14} aria-hidden="true" />
          </>
        )}
      </span>
      <SaveError error={error} />
    </Fact>
  )
}

/** The entry's text, on a sheet of its own: the user's, else the one built from the work journal,
 * which a dot by the title brings back. */
export function ContextSheet({ entry, locked, onSave }: FieldProps) {
  const id = useId()
  const { state, track } = useSaveState()
  // Reverting starts the editor over, without what it may still hold unsaved.
  const [resets, setResets] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const { contextLabel, contextPlaceholder } = KINDS[entry.kind]
  const own = entry.context || null
  const journal = entry.journal_context || null

  const save = (text: string) => {
    setError(null)
    // Exactly the journal's text is no edit at all.
    return track(onSave({ context: text && text !== journal ? text : null }))
  }

  return (
    <section className="sheet" aria-labelledby={id}>
      <header className="sheet-head wh-sheet-head">
        <h3 id={id}>
          <SaveSlide
            state={state}
            revert={{
              edited: own !== null && journal !== null,
              onRevert: () =>
                void save('').then(
                  () => setResets((n) => n + 1),
                  (e) => setError(describeError(e)),
                ),
              label: 'Edited by you. Revert to the text from your work journal',
              disabled: locked,
            }}
          >
            {contextLabel}
          </SaveSlide>
        </h3>
        <SaveAnnouncement state={state} />
      </header>
      <div className="app-sheet-card">
        <EditableText
          key={resets}
          className="wh-context"
          value={own ?? journal ?? ''}
          fallback={journal ?? ''}
          label={contextLabel}
          placeholder={contextPlaceholder}
          disabled={locked}
          onSave={save}
        >
          {(text) => text}
        </EditableText>
        <SaveError error={error} />
        {journal && own && (
          <div className="pl-own">
            <span className="pl-field">From your work journal</span>
            <p>{journal}</p>
          </div>
        )}
        {journal && !own && (
          <MagpieSays compact className="wh-journal-says">
            I wrote this from your work journal. Click the text to make it your own.
          </MagpieSays>
        )}
      </div>
    </section>
  )
}
