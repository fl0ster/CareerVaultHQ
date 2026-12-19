import { type ReactNode, useId, useState } from 'react'
import { BookOpen, ChevronDown, Trophy } from 'lucide-react'
import { formatDay, type WorkMode } from '../applications/api.ts'
import WorkModeSwitch from '../applications/WorkModeSwitch.tsx'
import CompanyPicker from '../companies/CompanyPicker.tsx'
import { describeError } from '../cv/api.ts'
import { splitTech } from '../cv/pipeline.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import PlacePicker from '../places/PlacePicker.tsx'
import DateTimePicker from '../shell/DateTimePicker.tsx'
import EditableText from '../shell/EditableText.tsx'
import { pageHref } from '../shell/nav.ts'
import SaveSlide, { type Revert, SaveAnnouncement } from '../shell/SaveSlide.tsx'
import { type SaveState, useSaveState } from '../shell/useSaveState.ts'
import type { EntryKind, WorkHistoryEntry, WorkHistoryInput } from './api.ts'
import { toDraft, toInput, withKind } from './draft.ts'
import { isPoint, KIND_ORDER, KINDS } from './kinds.ts'
import { formatMonth } from './timeline-model.ts'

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

export function SaveError({ error }: { error: string | null }) {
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

type HeaderProps = FieldProps & {
  /** Why a change was not saved; shown under the header. */
  onError: (error: string | null) => void
}

/** The role, degree or certificate name: the heading of the page. It shows the saves of all that the
 * header holds. */
export function RoleTitle({ entry, locked, onSave, id, state }: FieldProps & { id: string; state: SaveState }) {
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
            onSave={(role) => onSave({ role })}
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

/** "Mar 2021 – present", "Issued Jun 2020", "Starts 1 Jan 2027": a click on the start or
 * the end picks another day. The end can be no earlier than the start. */
export function PeriodField({ entry, locked, onSave, onError }: HeaderProps) {
  const { date_start: start, date_end: end } = entry
  const point = isPoint(entry)
  const save = (changes: Partial<WorkHistoryInput>) => {
    onError(null)
    onSave(changes).catch((e) => onError(describeError(e)))
  }
  return (
    <span className="wh-period">
      {point ? 'Issued ' : entry.pending ? 'Starts ' : ''}
      <DateTimePicker
        dateOnly
        value={start}
        max={end ?? undefined}
        text={entry.pending ? formatDay(start) : formatMonth(start)}
        label={point ? 'Date' : 'Start date'}
        disabled={locked}
        onChange={(date_start) => save({ date_start })}
      />
      {point || (entry.pending && !end) ? ' · ' : ' – '}
      <DateTimePicker
        dateOnly
        value={end ?? ''}
        min={start}
        text={end ? formatMonth(end) : point || entry.pending ? 'add an end date' : 'present'}
        label="End date"
        clearable
        clearLabel={KINDS[entry.kind].openEnded}
        disabled={locked}
        onChange={(date) => save({ date_end: date || null })}
      />
    </span>
  )
}

/** Job, education or certificate, as a pill in its colour. A job stays one; the others can be changed. */
export function KindPill({ entry, locked, onSave, onError }: HeaderProps) {
  const { icon: Icon, label } = KINDS[entry.kind]

  const save = (kind: EntryKind) => {
    const place = [entry.location, entry.country].filter(Boolean).join(', ')
    const lost =
      kind === 'job'
        ? 'A job can’t be turned back into education or a certificate.'
        : place && !KINDS[kind].showLocation
          ? `A ${KINDS[kind].noun} has no location: “${place}” will be removed.`
          : null
    if (lost && !window.confirm(`Change the type to ${KINDS[kind].label}?\n\n${lost}`)) return
    onError(null)
    onSave(toInput(withKind(toDraft(entry), kind))).catch((e) => onError(describeError(e)))
  }

  return (
    <span className="wh-kind-badge wh-kind-pill" title="Type of entry">
      <Icon size={13} aria-hidden="true" />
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
          <ChevronDown size={13} aria-hidden="true" />
        </>
      )}
    </span>
  )
}

/** The employer, institution or issuer, by its name alone. An employer is picked from the known
 * companies or typed; one that continues `previous` stays at its employer. */
export function OrganisationField({ entry, previous, locked, onSave, onError }: HeaderProps & { previous?: WorkHistoryEntry }) {
  const info = KINDS[entry.kind]
  if (previous) {
    return (
      <span className="wh-org" title={`The employer of ${previous.role}, which this role continues`}>
        {entry.employer}
      </span>
    )
  }
  if (entry.kind === 'job') {
    return (
      <CompanyPicker
        value={entry.employer}
        companyId={entry.company_id}
        label={info.organisation}
        disabled={locked}
        onChange={(employer) => {
          onError(null)
          onSave({ employer }).catch((e) => onError(describeError(e)))
        }}
      />
    )
  }
  return (
    <span className="wh-org">
      <EditableText
        value={entry.employer}
        label={info.organisation}
        placeholder={`Add the ${info.organisation.toLowerCase()}`}
        singleLine
        disabled={locked}
        onSave={(employer) => onSave({ employer })}
      >
        {(text) => text}
      </EditableText>
    </span>
  )
}

/** The city and country a position was held or a degree was studied for in. */
export function LocationField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  const [error, setError] = useState<string | null>(null)
  return (
    <Fact title="Location" state={state}>
      <div className="wh-fact-text">
        <PlacePicker
          city={entry.location ?? ''}
          country={entry.country ?? ''}
          label="Location"
          disabled={locked}
          onChange={({ city, country }) => {
            setError(null)
            track(onSave({ location: city || null, country: country || null })).catch((e) => setError(describeError(e)))
          }}
        />
      </div>
      <SaveError error={error} />
    </Fact>
  )
}

/** How far a position is remote, switched as on an application. The mode it has, picked again, is
 * unset. */
export function WorkModeField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  const [error, setError] = useState<string | null>(null)
  const pick = (mode: WorkMode) => {
    setError(null)
    track(onSave({ work_mode: mode === entry.work_mode ? null : mode })).catch((e) => setError(describeError(e)))
  }
  return (
    <Fact title="Work mode" state={state}>
      <WorkModeSwitch
        value={entry.work_mode}
        onPick={pick}
        titleOf={(key, label) => (key === entry.work_mode ? `${label} (click to unset)` : label)}
        disabled={locked}
      />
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

/** The switch that keeps the entry off generated CVs. Its eye closes as it turns on. */
export function OffCvField({ entry, locked, onSave }: FieldProps) {
  const { state, track } = useSaveState()
  const [picked, setPicked] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)
  const hidden = picked ?? entry.exclude_from_cv

  const toggle = () => {
    // Not disabled while it saves: that would drop the keyboard focus.
    if (picked !== null) return
    setPicked(!hidden)
    setError(null)
    track(onSave({ exclude_from_cv: !hidden }))
      .catch((e) => setError(describeError(e)))
      .finally(() => setPicked(null))
  }

  return (
    <div className="wh-fact">
      <button type="button" role="switch" aria-checked={hidden} className="wh-hide-cv" disabled={locked} onClick={toggle}>
        <span className="wh-hide-cv-track" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <path className="lid-upper" d="M2 12q10-13 20 0" />
            <path className="lid-lower" d="M2 12q10 13 20 0" />
            <circle cx="12" cy="12" r="2.8" />
            <path className="lashes" d="M12 15.9v3.2M6.5 14.8l-1.7 2.6M17.5 14.8l1.7 2.6" />
          </svg>
        </span>
        Hide from CV
      </button>
      <SaveAnnouncement state={state} />
      <SaveError error={error} />
    </div>
  )
}

/** To the work journal of a position: the current one's, or one that has notes. */
function JournalLink({ entry }: { entry: WorkHistoryEntry }) {
  const notes = entry.journal_count
  const current = entry.date_end === null && !entry.pending
  if (entry.kind !== 'job' || (!notes && !current)) return null
  return (
    <a className="button secondary" href={pageHref('employment', entry.id)}>
      <BookOpen size={14} aria-hidden="true" />
      <span>
        Work journal
        {notes > 0 && <span className="wh-journal-notes">{` · ${notes} note${notes === 1 ? '' : 's'}`}</span>}
      </span>
    </a>
  )
}

/** To the application whose accepted offer created the entry. */
function OfferLink({ entry }: { entry: WorkHistoryEntry }) {
  if (entry.application_id === null) return null
  return (
    <a className="button secondary" href={pageHref('applications', entry.application_id)} aria-label="Accepted offer">
      <Trophy size={14} aria-hidden="true" />
      <span>Accepted offer</span>
    </a>
  )
}

/** The entry's text, on a sheet of its own: the user's, else the one built from the work journal,
 * which a dot by the title brings back. Its foot has what concerns the entry as a whole (`children`). */
export function ContextSheet({ entry, locked, onSave, children }: FieldProps & { children: ReactNode }) {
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
        <div className="wh-sheet-links">
          <OfferLink entry={entry} />
          <JournalLink entry={entry} />
        </div>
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
      <footer className="wh-sheet-foot">{children}</footer>
    </section>
  )
}
