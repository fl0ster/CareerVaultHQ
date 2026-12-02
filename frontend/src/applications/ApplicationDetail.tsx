import { type ReactNode, useRef, useState } from 'react'
import { Check, ExternalLink, Flag, GripVertical, Pencil, Trash2, Undo2 } from 'lucide-react'
import { describeError, overrideCount } from '../cv/api.ts'
import '../cv/cv.css'
import '../interviews/interviews.css'
import TechPills from '../jobs/TechPills.tsx'
import { jobsApi, notifyJobsChanged } from '../jobs/api.ts'
import {
  type Application,
  type ApplicationEvent,
  type ApplicationStatus,
  type EventUpdate,
  type PlannedRound,
  isFinalStatus,
  ACCEPTED_STATUS,
  APPLIED_STATUS,
  CLOSED_STATUS,
  DECLINED_STATUS,
  INITIAL_ONLY_STATUS,
  INTERVIEW_STATUS,
  MAX_INTERVIEW_ROUNDS,
  OFFER_STATUS,
  REJECTED_STATUS,
  pickableStatuses,
  applicationsApi,
  formatDay,
  formatDuration,
  fromLocalInput,
  heldRounds,
  historyEvents,
  isAutoEvent,
  notifyApplicationsChanged,
  serverDate,
  toLocalInput,
} from './api.ts'
import ApplicationCv from './ApplicationCv.tsx'
import CvSettingsPane from './CvSettingsPane.tsx'
import Salary from './Salary.tsx'
import WorkMode from './WorkMode.tsx'
import StatusBadge from './StatusBadge.tsx'
import { AcceptOfferButton, DeclineOfferButton } from './OfferActions.tsx'
import { pageHref } from '../shell/nav.ts'
import '../offers/offers.css'
import CareerGrowth from '../offers/CareerGrowth.tsx'

type Props = {
  application: Application
  statuses: ApplicationStatus[]
  /** The job's technologies, shown quietly in the left column. */
  technologies: string[]
  /** The job's parsed description (`undefined` while loading, `null` when there is none). */
  description: string | null | undefined
  onChange: (application: Application) => void
  /** The offer was accepted (the application is now `ACCEPTED`). */
  onAccepted: (application: Application) => void
  /** The application was deleted (Shortlisted reverted in the status history). */
  onRemoved?: () => void
}

/** Runs an API call, tracking busy state and turning failures into an error message. */
function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true)
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(describeError(e))
      return undefined
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run }
}

/** Suggestions for the kind of an interview round. */
const ROUND_TYPES = [
  'HR screening',
  'Culture match',
  'Technical',
  'Live coding',
  'System design',
  'Home assignment',
  'Hiring manager',
  'Team meeting',
  'Final',
]
const ROUND_TYPES_ID = 'interview-round-types'

const DURATIONS = [15, 30, 45, 60, 90, 120, 180, 240]

function DurationSelect({
  value,
  onChange,
  disabled,
}: {
  value: number | null
  onChange: (minutes: number | null) => void
  disabled?: boolean
}) {
  return (
    <select
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      disabled={disabled}
      aria-label="Duration"
      title="Duration"
    >
      <option value="">Duration…</option>
      {DURATIONS.map((m) => (
        <option key={m} value={m}>
          {formatDuration(m)}
        </option>
      ))}
    </select>
  )
}

/** Small icon-only button for the actions of a step. */
function IconButton({
  label,
  onClick,
  disabled,
  danger,
  children,
}: {
  label: string
  onClick: () => void
  disabled?: boolean
  danger?: boolean
  children: ReactNode
}) {
  return (
    <button
      type="button"
      className={`app-icon-btn${danger ? ' danger' : ''}`}
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
    >
      {children}
    </button>
  )
}

/** Colour class of a step: each state's dot (and the line below it) takes the state's colour. */
const stepTone = (key: string) => `tone-${key.toLowerCase()}`

/** Earliest `datetime-local` value a state of `key` may be dated at (`undefined`: no limit):
 * not before APPLIED once it is recorded, and an interview round or APPLIED itself not before
 * SHORTLISTED. `self` is the event being edited, left out of the reference points. */
function earliestFor(application: Application, key: string, self?: number): string | undefined {
  if (key === INITIAL_ONLY_STATUS) return undefined
  const at = (status: string) =>
    application.events.find((e) => e.id !== self && e.status.key === status && e.occurred_at)?.occurred_at
  const applied = key === APPLIED_STATUS ? undefined : at(APPLIED_STATUS)
  if (applied) return toLocalInput(applied)
  if (key !== INTERVIEW_STATUS && key !== APPLIED_STATUS) return undefined
  const shortlisted = at(INITIAL_ONLY_STATUS)
  return shortlisted ? toLocalInput(shortlisted) : undefined
}

/** Error message when `when` (a `datetime-local` value) is before `min`. */
function tooEarly(when: string, min: string | undefined): string | null {
  // Same fixed-width format, so the strings compare like the dates.
  return when && min && when < min ? `Pick a date on or after ${new Date(min).toLocaleString()}.` : null
}

/** A round's name (its custom one, or `defaultName` such as "Round 2"), clicked to rename it in
 * place. Enter or leaving the field saves, Escape cancels; an empty name restores the default. */
function RoundName({
  title,
  defaultName,
  onSave,
  disabled,
}: {
  title: string
  defaultName: string
  onSave: (title: string) => void
  disabled?: boolean
}) {
  const [draft, setDraft] = useState(title)
  const [renaming, setRenaming] = useState(false)

  const commit = () => {
    setRenaming(false)
    if (draft.trim() !== title) onSave(draft.trim())
  }
  const cancel = () => {
    setDraft(title)
    setRenaming(false)
  }

  return renaming ? (
    <input
      type="text"
      className="app-round-name-input"
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') commit()
        else if (e.key === 'Escape') cancel()
      }}
      list={ROUND_TYPES_ID}
      placeholder={defaultName}
      aria-label={`${defaultName}: name`}
      maxLength={128}
      autoFocus
    />
  ) : (
    <button
      type="button"
      className="app-round-name"
      onClick={() => {
        setDraft(title)
        setRenaming(true)
      }}
      disabled={disabled}
      title="Click to rename (e.g. Technical); leave empty for the default name"
    >
      {title || defaultName}
    </button>
  )
}

/** Confirmation asked before a held round goes back to the planned rounds. */
const undoRoundQuestion = (event: ApplicationEvent) =>
  `Mark ${event.title ? `the "${event.title}"` : 'this'} round as not held? It goes back to the planned rounds.`

/** The current round's controls: a rounded rectangle running down from under its dot, with
 * "mark as held" (check) and "undo the latest held round" (revert). Only the current step has
 * it, so it is always visible what can be changed and where. A missing handler disables its
 * button. */
function RoundPanel({
  label = 'Round status',
  holdLabel,
  revertLabel,
  onHold,
  onRevert,
  busy,
}: {
  label?: string
  holdLabel: string
  revertLabel: string
  onHold?: () => void
  onRevert?: () => void
  busy: boolean
}) {
  return (
    <span className="app-round-panel" role="group" aria-label={label}>
      <button
        type="button"
        className="app-round-panel-btn hold"
        onClick={onHold}
        disabled={busy || !onHold}
        title={holdLabel}
        aria-label={holdLabel}
      >
        <Check size={14} strokeWidth={3} aria-hidden="true" />
      </button>
      <button
        type="button"
        className="app-round-panel-btn revert"
        onClick={onRevert}
        disabled={busy || !onRevert}
        title={revertLabel}
        aria-label={revertLabel}
      >
        <Undo2 size={14} strokeWidth={2.5} aria-hidden="true" />
      </button>
    </span>
  )
}

/** A recorded state: a filled, checked dot in the state's colour, its name and date beside it
 * and the note under it. The latest one (the application's current state) is ringed. */
function EventRow({
  application,
  event,
  name,
  roundName,
  current,
  panel,
  statuses,
  onChange,
  onRemoved,
}: {
  application: Application
  event: ApplicationEvent
  /** The application was deleted (Shortlisted reverted from its panel). */
  onRemoved?: () => void
  /** The last held round once every round is held: shows the round panel (revert only). */
  panel?: boolean
  /** "Applied", "Technical"… */
  name: string
  /** For a held round, its default name ("Round 2"): the name is then renamed in place. */
  roundName?: string
  /** The application's current state. */
  current: boolean
  statuses: ApplicationStatus[]
  onChange: (application: Application) => void
}) {
  const [editing, setEditing] = useState(false)
  const [status, setStatus] = useState(event.status.key)
  const [note, setNote] = useState(event.note)
  const [duration, setDuration] = useState(event.duration_minutes)
  const [when, setWhen] = useState(toLocalInput(event.occurred_at))
  const { busy, error, run } = useAction()
  // Removing a held interview round turns it back into a planned one.
  const isHeldRound = event.status.key === INTERVIEW_STATUS && !event.stage_entry
  // SHORTLISTED is fixed for good; ACCEPTED / DECLINED can only be removed (undoing the answer);
  // a held round stays a round.
  const locked = event.status.key === INITIAL_ONLY_STATUS
  const statusLocked =
    locked || isHeldRound || event.status.key === ACCEPTED_STATUS || event.status.key === DECLINED_STATUS
  const isRound = status === INTERVIEW_STATUS
  const min = earliestFor(application, status, event.id)
  const dateError = when !== toLocalInput(event.occurred_at) ? tooEarly(when, min) : null

  const startEdit = () => {
    setStatus(event.status.key)
    setNote(event.note)
    setDuration(event.duration_minutes)
    setWhen(toLocalInput(event.occurred_at))
    setEditing(true)
  }

  const save = async () => {
    // The input only has minute precision: re-sending an untouched value would truncate
    // the stored timestamp, so the date is sent only when the user actually changed it.
    const dateChanged = when !== toLocalInput(event.occurred_at)
    const updated = await run(() =>
      applicationsApi.updateEvent(application.id, event.id, {
        ...(statusLocked ? {} : { status }),
        note,
        duration_minutes: duration,
        ...(dateChanged ? { occurred_at: fromLocalInput(when) } : {}),
      }),
    )
    if (updated) {
      onChange(updated)
      setEditing(false)
    }
  }

  const rename = async (title: string) => {
    const updated = await run(() => applicationsApi.updateEvent(application.id, event.id, { title }))
    if (updated) onChange(updated)
  }

  const remove = async () => {
    const question = isHeldRound
      ? undoRoundQuestion(event)
      : event.status.key === ACCEPTED_STATUS
        ? `Undo accepting the offer? The application goes back to "Offer" and the position it added to My Career is deleted.`
        : event.status.key === DECLINED_STATUS
          ? `Undo declining the offer? The application goes back to "Offer".`
          : event.status.key === APPLIED_STATUS && application.events.some((e) => e.status.key !== APPLIED_STATUS && e.status.key !== INITIAL_ONLY_STATUS)
            ? `Remove the "Applied" state? Every later state (interviews, offer, rejection…) is undone: held rounds go back to planned and the job back to Jobs.`
            : `Remove the "${event.status.label}" state?`
    if (!window.confirm(question)) return
    const updated = await run(() => applicationsApi.removeEvent(application.id, event.id))
    if (updated) onChange(updated)
  }

  // The current Shortlisted / Applied state gets the same panel: advance to the state's default
  // successor, or revert (Applied back to Shortlisted; Shortlisted out of the applications).
  const stage = current && (event.status.key === INITIAL_ONLY_STATUS || event.status.key === APPLIED_STATUS)
  const nextStatus = stage ? statuses.find((s) => s.key === event.status.next_key) : undefined

  const advance = async () => {
    if (!nextStatus) return
    const updated = await run(async () => {
      const entered = await applicationsApi.addEvent(application.id, { status: nextStatus.key })
      // Entering the interview stage starts with its first round planned (not held).
      return nextStatus.key === INTERVIEW_STATUS && entered.planned_events.length === 0
        ? applicationsApi.setInterviewRounds(application.id, 1)
        : entered
    })
    if (updated) onChange(updated)
  }

  const unshortlist = async () => {
    if (!window.confirm('Remove from applications? Its notes and history are deleted and the job goes back to the Jobs inbox.')) return
    const done = await run(async () => {
      await applicationsApi.remove(application.id)
      await jobsApi.clearDecision(application.job.id)
      return true
    })
    if (done) {
      notifyApplicationsChanged()
      notifyJobsChanged()
      onRemoved?.()
    }
  }

  const stepClass = `iv-step is-held is-done ${stepTone(event.status.key)}${current ? ' is-current' : ''}`
  const dot = (
    <span className="app-step-rail">
      <span className="iv-step-dot" aria-hidden="true">
        <Check size={12} strokeWidth={3} />
      </span>
      {panel && !editing && (
        <RoundPanel
          holdLabel="Every round is held: record the outcome below"
          revertLabel={`Undo ${name}: back to the planned rounds`}
          onRevert={() => void remove()}
          busy={busy}
        />
      )}
      {stage && !editing && (
        <RoundPanel
          label="Status steps"
          holdLabel={nextStatus ? `Move to ${nextStatus.label}` : 'No next status'}
          revertLabel={locked ? 'Remove from applications' : 'Back to Shortlisted'}
          onHold={nextStatus ? () => void advance() : undefined}
          onRevert={() => void (locked ? unshortlist() : remove())}
          busy={busy}
        />
      )}
    </span>
  )

  if (editing) {
    return (
      <li className={`${stepClass} editing`}>
        {dot}
        <div className="app-step-body">
          <div className="app-form-row">
            {statusLocked ? (
              <StatusBadge status={event.status} auto={isAutoEvent(event)} />
            ) : (
              <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
                {pickableStatuses(statuses)
                  // Rounds come only from the round count, so no other state turns into one.
                  .filter((s) => s.key !== INTERVIEW_STATUS)
                  .filter(
                    (s) =>
                      s.key !== APPLIED_STATUS ||
                      !application.events.some((e) => e.id !== event.id && e.status.key === APPLIED_STATUS),
                  )
                  .map((s) => (
                    <option key={s.key} value={s.key}>
                      {s.label}
                    </option>
                  ))}
              </select>
            )}
            <input type="datetime-local" value={when} min={min} onChange={(e) => setWhen(e.target.value)} />
          </div>
          {isRound && (
            <div className="app-form-row app-round-fields">
              <DurationSelect value={duration} onChange={setDuration} />
            </div>
          )}
          <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note for this state" rows={2} />
          <div className="app-buttons">
            <button type="button" className="small" onClick={save} disabled={busy || !!dateError}>
              {busy ? 'Saving…' : 'Save'}
            </button>
            <button type="button" className="secondary small" onClick={() => setEditing(false)} disabled={busy}>
              Cancel
            </button>
          </div>
          {(dateError || error) && <p className="error">{dateError || error}</p>}
        </div>
      </li>
    )
  }

  const dateLine = [
    serverDate(event.occurred_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }),
    formatDuration(event.duration_minutes),
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    <li className={stepClass}>
      {dot}
      <div className="app-step-body">
        <div className="app-step-head">
          <span className="iv-step-name">
            {isAutoEvent(event) && (
              <span className="app-status-auto" title="Recorded automatically from a Gmail rejection mail">
                ⚡
              </span>
            )}
            {roundName ? (
              <RoundName title={event.title} defaultName={roundName} onSave={(t) => void rename(t)} disabled={busy} />
            ) : (
              name
            )}
          </span>
          {current && <span className="sr-only">(current state)</span>}
          <span className="app-step-actions">
            <IconButton label="Edit" onClick={startEdit} disabled={busy}>
              <Pencil size={14} aria-hidden="true" />
            </IconButton>
            {/* A held round is undone only from the current step's panel. */}
            {!locked && !isHeldRound && (
              <IconButton label="Remove" onClick={remove} disabled={busy} danger>
                <Trash2 size={14} aria-hidden="true" />
              </IconButton>
            )}
          </span>
        </div>
        <span className="iv-step-when">{dateLine}</span>
        {event.note && <p className="app-note">{event.note}</p>}
        {error && <p className="error">{error}</p>}
      </div>
    </li>
  )
}

/** A planned round's part in reordering the planned rounds (state kept by the parent). */
type RoundDrag = {
  /** Some planned round is being dragged. */
  active: boolean
  /** This round is the one being dragged. */
  dragging: boolean
  /** Where the dragged round would land, relative to this one. */
  dropAt: 'before' | 'after' | null
  onDragStart: () => void
  onDragOver: (after: boolean) => void
  onDrop: () => void
  onDragEnd: () => void
  /** Moves this round one place up (-1) or down (1). */
  onMove: (delta: -1 | 1) => void
}

/** A planned interview round: a dashed, numbered dot, edited inline (each field saves when it
 * is left; the parent remounts it when the stored values change). */
function PlannedEventRow({
  application,
  event,
  index,
  current,
  lastHeld,
  drag,
  onChange,
}: {
  application: Application
  event: PlannedRound
  /** Position among all rounds (0-based). */
  index: number
  /** The next round to be held (never once the application is final): ringed, as in the
   * interview card's stepper, and the only round with the round panel. */
  current: boolean
  /** The latest held round, which the current round's panel can undo. */
  lastHeld?: ApplicationEvent
  /** Reordering among the planned rounds (left out when there is nothing to reorder). */
  drag?: RoundDrag
  onChange: (application: Application) => void
}) {
  // The row is only draggable while the pointer is down on its handle, so its fields keep
  // their own mouse behaviour (selecting text...).
  const [armed, setArmed] = useState(false)
  const [note, setNote] = useState(event.note)
  const [when, setWhen] = useState(event.occurred_at ? toLocalInput(event.occurred_at) : '')
  const { busy, error, run } = useAction()
  const final = isFinalStatus(application.status)
  const min = earliestFor(application, INTERVIEW_STATUS)
  const dateError = tooEarly(when, min)

  const save = async (changes: EventUpdate) => {
    const updated = await run(() => applicationsApi.updateEvent(application.id, event.id, changes))
    if (updated) onChange(updated)
  }

  const defaultName = `Round ${index + 1}`
  const saveNote = () => {
    if (note !== event.note) void save({ note })
  }
  const saveWhen = () => {
    const stored = event.occurred_at ? toLocalInput(event.occurred_at) : ''
    if (when !== stored && !tooEarly(when, min)) void save({ occurred_at: when ? fromLocalInput(when) : null })
  }

  const revert = async () => {
    if (!lastHeld || !window.confirm(undoRoundQuestion(lastHeld))) return
    const updated = await run(() => applicationsApi.removeEvent(application.id, lastHeld.id))
    if (updated) onChange(updated)
  }

  // Before any round is held, the first round's revert leaves the interview stage: back to
  // Applied, with this round removed.
  const leaveStage = async () => {
    if (!window.confirm(`Remove ${event.title ? `the "${event.title}"` : 'this'} round and go back to Applied?`)) return
    const updated = await run(async () => {
      await applicationsApi.addEvent(application.id, { status: APPLIED_STATUS })
      return applicationsApi.removeEvent(application.id, event.id)
    })
    if (updated) onChange(updated)
  }
  const firstRound = !lastHeld && index === 0

  const dropClass = drag?.dropAt ? ` drop-${drag.dropAt}` : ''
  return (
    <li
      className={`iv-step is-upcoming app-planned${final ? ' not-held' : ''}${current ? ' is-current has-panel' : ''}${drag?.dragging ? ' dragging' : ''}${dropClass}`}
      draggable={!!drag && armed}
      onDragStart={(e) => {
        if (!drag) return
        e.dataTransfer.effectAllowed = 'move'
        e.dataTransfer.setData('text/plain', String(event.id))
        drag.onDragStart()
      }}
      onDragOver={(e) => {
        if (!drag?.active) return
        e.preventDefault()
        const box = e.currentTarget.getBoundingClientRect()
        drag.onDragOver(e.clientY > box.top + box.height / 2)
      }}
      onDrop={(e) => {
        if (!drag?.active) return
        e.preventDefault()
        drag.onDrop()
      }}
      onDragEnd={() => {
        setArmed(false)
        drag?.onDragEnd()
      }}
    >
      <span className="app-step-rail">
        {/* Left of the dot, in the timeline's gutter. */}
        {drag && (
          <button
            type="button"
            className="app-drag-handle"
            data-round-handle={event.id}
            onPointerDown={() => setArmed(true)}
            onPointerUp={() => setArmed(false)}
            onKeyDown={(e) => {
              const delta = e.key === 'ArrowUp' ? -1 : e.key === 'ArrowDown' ? 1 : 0
              if (!delta) return
              e.preventDefault()
              drag.onMove(delta)
            }}
            disabled={busy}
            title="Drag to reorder (or use ↑ / ↓)"
            aria-label={`Reorder round ${index + 1}: drag, or press up or down arrow`}
          >
            <GripVertical size={14} aria-hidden="true" />
          </button>
        )}
        <span className="iv-step-dot" aria-hidden="true">
          {index + 1}
        </span>
        {/* Rounds are held in order: only the next one has the panel. */}
        {current && (
          <RoundPanel
            holdLabel={`Mark round ${index + 1} as held`}
            revertLabel={
              lastHeld
                ? `Undo round ${index}: back to the planned rounds`
                : firstRound
                  ? 'Remove this round: back to Applied'
                  : 'No held round to undo'
            }
            onHold={() => void save({ planned: false })}
            onRevert={lastHeld ? () => void revert() : firstRound ? () => void leaveStage() : undefined}
            busy={busy}
          />
        )}
      </span>
      <div className="app-step-body">
        <div className="app-step-head">
          <span className="iv-step-name">
            <RoundName
              title={event.title}
              defaultName={defaultName}
              onSave={(title) => void save({ title })}
              disabled={busy}
            />
            {final && <span className="app-round-label">· not held</span>}
          </span>
        </div>
        <div className="app-form-row app-round-fields">
          <DurationSelect
            value={event.duration_minutes}
            onChange={(minutes) => void save({ duration_minutes: minutes })}
            disabled={busy}
          />
          <input
            type="datetime-local"
            value={when}
            min={min}
            onChange={(e) => setWhen(e.target.value)}
            onBlur={saveWhen}
            aria-label={`Round ${index + 1}: scheduled for`}
            title="Scheduled for (optional)"
            disabled={busy}
          />
        </div>
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          onBlur={saveNote}
          placeholder="Note (optional)"
          aria-label={`Round ${index + 1}: note`}
          rows={1}
          disabled={busy}
        />
        {(dateError || error) && <p className="error">{dateError || error}</p>}
      </div>
    </li>
  )
}

/** The states that can end the interview stage, in the order offered. */
const OUTCOME_STATUSES = [OFFER_STATUS, REJECTED_STATUS, CLOSED_STATUS]

/** After the last round is held: a closing step with a dashed dot whose buttons record how the
 * interviews ended (Offer / Rejected / Closed). */
function OutcomeRow({
  application,
  statuses,
  onChange,
}: {
  application: Application
  statuses: ApplicationStatus[]
  onChange: (application: Application) => void
}) {
  const { busy, error, run } = useAction()
  const options = OUTCOME_STATUSES.flatMap((key) => statuses.filter((s) => s.key === key))
  if (options.length === 0) return null

  const pick = async (key: string) => {
    const updated = await run(() => applicationsApi.addEvent(application.id, { status: key }))
    if (updated) onChange(updated)
  }

  return (
    <li className="iv-step is-upcoming app-outcome">
      <span className="iv-step-dot" aria-hidden="true">
        <Flag size={12} strokeWidth={2.5} />
      </span>
      <div className="app-step-body">
        <div className="app-step-head">
          <span className="iv-step-name">
            Outcome <span className="app-outcome-hint">· all rounds done</span>
          </span>
        </div>
        <div className="app-outcome-choices" role="group" aria-label="Record the outcome">
          {options.map((s) => (
            <button
              key={s.key}
              type="button"
              className={`app-outcome-btn ${stepTone(s.key)}`}
              onClick={() => void pick(s.key)}
              disabled={busy}
            >
              {s.label}
            </button>
          ))}
        </div>
        {error && <p className="error">{error}</p>}
      </div>
    </li>
  )
}

/** Number of interview rounds (held + planned): −/+ stepper around an editable count. */
function InterviewPlan({
  application,
  onChange,
}: {
  application: Application
  onChange: (application: Application) => void
}) {
  const { busy, error, run } = useAction()
  const held = heldRounds(application).length
  const rounds = held + application.planned_events.length
  // The parent keys this by `rounds`, so the draft restarts from every stored change.
  const [draft, setDraft] = useState(rounds ? String(rounds) : '')

  const set = async (n: number) => {
    const next = Math.min(Math.max(n, held), MAX_INTERVIEW_ROUNDS)
    if (next === rounds) return setDraft(rounds ? String(rounds) : '')
    const updated = await run(() => applicationsApi.setInterviewRounds(application.id, next))
    if (updated) onChange(updated)
  }
  const commitDraft = () => void set(Math.round(Number(draft)) || 0)

  return (
    <div className="app-plan">
      <span className="app-stepper">
        <button
          type="button"
          className="secondary small"
          aria-label="One round fewer"
          onClick={() => set(rounds - 1)}
          disabled={busy || rounds <= held}
        >
          −
        </button>
        <input
          type="number"
          min={held}
          max={MAX_INTERVIEW_ROUNDS}
          value={draft}
          placeholder="—"
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commitDraft}
          onKeyDown={(e) => e.key === 'Enter' && commitDraft()}
          aria-label="Number of interview rounds"
          disabled={busy}
        />
        <button
          type="button"
          className="secondary small"
          aria-label="One more round"
          onClick={() => set(rounds + 1)}
          disabled={busy || rounds >= MAX_INTERVIEW_ROUNDS}
        >
          +
        </button>
      </span>
      {error && <p className="error">{error}</p>}
    </div>
  )
}

/** The offer stage: the agreed start date (saved when changed) and accepting or declining
 * the offer. */
function OfferBox({
  application,
  onChange,
  onAccepted,
}: {
  application: Application
  onChange: (application: Application) => void
  onAccepted: (application: Application) => void
}) {
  const [startDate, setStartDate] = useState(application.start_date ?? '')
  const { busy, error, run } = useAction()
  const [acceptError, setAcceptError] = useState<string | null>(null)

  const saveStartDate = async () => {
    if (startDate === (application.start_date ?? '')) return
    const updated = await run(() => applicationsApi.setStartDate(application.id, startDate || null))
    if (updated) onChange(updated)
  }

  return (
    <div className="app-offer-box">
      <label className="app-offer-start">
        <span>Start date</span>
        <input
          type="date"
          value={startDate}
          disabled={busy}
          onChange={(e) => setStartDate(e.target.value)}
          onBlur={() => void saveStartDate()}
        />
      </label>
      <AcceptOfferButton
        // The date on screen, even while it is still being saved.
        application={{ ...application, start_date: startDate || null }}
        label="Accept offer"
        onAccepted={onAccepted}
        onError={setAcceptError}
      />
      <DeclineOfferButton application={application} label="Decline offer" onDeclined={onChange} />
      <p className="muted app-offer-hint">
        Accepting moves the position to My Career{startDate ? '' : ' (you will be asked for the start date)'};
        declining closes the application. Remove the offer state instead to record more steps.
      </p>
      {(error || acceptError) && <p className="error">{error ?? acceptError}</p>}
    </div>
  )
}

/** Free-text notes about the position: a draft saved with the Save button (or Ctrl/⌘+Enter). */
function NotesPane({
  application,
  onChange,
}: {
  application: Application
  onChange: (application: Application) => void
}) {
  const [draft, setDraft] = useState(application.notes)
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()
  const dirty = draft !== application.notes

  const save = async () => {
    if (!dirty) return
    const updated = await run(() => applicationsApi.updateNotes(application.id, draft))
    if (updated) {
      onChange(updated)
      setSaved(true)
    }
  }

  return (
    <div className="app-notes">
      <textarea
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value)
          setSaved(false)
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) void save()
        }}
        placeholder="Your notes about this position…"
        aria-label="Notes about this position"
        rows={10}
        disabled={busy}
      />
      <div className="app-buttons">
        <button type="button" className="small" onClick={() => void save()} disabled={busy || !dirty}>
          {busy ? 'Saving…' : 'Save'}
        </button>
        {dirty && (
          <button type="button" className="secondary small" onClick={() => setDraft(application.notes)} disabled={busy}>
            Discard changes
          </button>
        )}
        {saved && !dirty && <span className="muted">Saved.</span>}
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  )
}

/** Body of the application view: the CV, salary & work mode, the interview round count and the
 * job's technologies in a narrow column on the left; beside it the status history (a vertical stepper),
 * how the latest CV was generated (CV Settings), notes about the position or the job description, switched by tabs, plus a
 * Link that opens the offer. */
export default function ApplicationDetail({
  application,
  statuses,
  technologies,
  description,
  onChange,
  onAccepted,
  onRemoved,
}: Props) {
  const [paneChoice, setPane] = useState<'history' | 'recommendation' | 'cv' | 'notes' | 'description'>('history')
  const isOffer = application.status?.key === OFFER_STATUS
  // The Recommendation tab exists only at the offer stage; leaving it falls back to the history.
  const pane = paneChoice === 'recommendation' && !isOffer ? 'history' : paneChoice
  const [cvSeen, setCvSeen] = useState(false)
  const held = heldRounds(application)
  const history = historyEvents(application)
  const status = application.status
  const final = isFinalStatus(status)
  // As in the interview card: while rounds are planned the next one is the current step (ringed);
  // otherwise the latest recorded state is.
  const upcoming = !final && application.planned_events.length > 0 && status?.key === INTERVIEW_STATUS
  // Every round held (none left planned) and the latest state is one of them: time to record how
  // the interviews ended.
  const roundsDone =
    status?.key === INTERVIEW_STATUS &&
    held.length > 0 &&
    application.planned_events.length === 0 &&
    history[history.length - 1] === held[held.length - 1]

  // Reordering the planned rounds: the dragged round and where it would land.
  const [dragId, setDragId] = useState<number | null>(null)
  const [dropAt, setDropAt] = useState<{ id: number; after: boolean } | null>(null)
  const reordering = useAction()
  const timeline = useRef<HTMLOListElement>(null)
  const plannedIds = application.planned_events.map((e) => e.id)
  const canReorder = !final && plannedIds.length > 1

  /** Saves `ids` as the new order of the planned rounds; `focus` is the position whose handle
   * gets the focus back afterwards (the rows remount with their moved contents). */
  const reorder = async (ids: number[], focus?: number) => {
    if (ids.every((id, i) => id === plannedIds[i])) return
    const updated = await reordering.run(() => applicationsApi.reorderPlanned(application.id, ids))
    if (!updated) return
    onChange(updated)
    if (focus !== undefined) {
      // The slots keep their ids (contents move between them), so the handle at `focus` is the
      // moved round's.
      requestAnimationFrame(() =>
        timeline.current?.querySelector<HTMLElement>(`[data-round-handle="${plannedIds[focus]}"]`)?.focus(),
      )
    }
  }
  const endDrag = () => {
    setDragId(null)
    setDropAt(null)
  }
  const roundDrag = (id: number, i: number): RoundDrag | undefined =>
    canReorder
      ? {
          active: dragId !== null,
          dragging: dragId === id,
          dropAt: dropAt && dropAt.id === id && dragId !== id ? (dropAt.after ? 'after' : 'before') : null,
          onDragStart: () => setDragId(id),
          onDragOver: (after) => setDropAt((d) => (d?.id === id && d.after === after ? d : { id, after })),
          onDrop: () => {
            const from = dragId
            const target = dropAt
            endDrag()
            if (from === null || !target || target.id === from) return
            const ids = plannedIds.filter((x) => x !== from)
            ids.splice(ids.indexOf(target.id) + (target.after ? 1 : 0), 0, from)
            void reorder(ids)
          },
          onDragEnd: endDrag,
          onMove: (delta) => {
            const to = i + delta
            if (to < 0 || to >= plannedIds.length) return
            const ids = [...plannedIds]
            ;[ids[i], ids[to]] = [ids[to], ids[i]]
            void reorder(ids, to)
          },
        }
      : undefined

  /** "Technical" (or "Round 2" when unnamed) for a held round, the state's label otherwise. */
  const eventName = (event: ApplicationEvent) => {
    const round = held.indexOf(event)
    if (round < 0) return event.status.label
    return event.title || `Round ${round + 1}`
  }

  return (
    <div className="app-detail">
      <aside className="app-aside">
        <ApplicationCv application={application} onChange={onChange} />
        <section className="app-section app-rounds" aria-labelledby={`app-rounds-${application.id}`}>
          <h3 id={`app-rounds-${application.id}`}>Interview rounds</h3>
          <InterviewPlan
            key={held.length + application.planned_events.length}
            application={application}
            onChange={onChange}
          />
        </section>
        <Salary application={application} onChange={onChange} />
        <WorkMode application={application} onChange={onChange} />
        {technologies.length > 0 && (
          <section className="app-section app-tech" aria-label="Technologies">
            <h3>Technologies</h3>
            <TechPills technologies={technologies} />
          </section>
        )}
      </aside>

      <section className="app-section app-history" aria-labelledby={`app-history-${application.id}`}>
        <div className="app-tabs" role="tablist" aria-label="Application">
          <button
            type="button"
            role="tab"
            id={`app-history-${application.id}`}
            aria-selected={pane === 'history'}
            onClick={() => setPane('history')}
          >
            Status history
          </button>
          {isOffer && (
            <button
              type="button"
              role="tab"
              aria-selected={pane === 'recommendation'}
              onClick={() => setPane('recommendation')}
            >
              Recommendation
            </button>
          )}
          <button
            type="button"
            role="tab"
            aria-selected={pane === 'cv'}
            onClick={() => {
              setPane('cv')
              setCvSeen(true)
            }}
          >
            CV Settings
            {overrideCount(application.cv_overrides) > 0 && (
              <span className="app-tab-dot" title="This CV has your edits" aria-label="(has edits)" />
            )}
          </button>
          <button type="button" role="tab" aria-selected={pane === 'notes'} onClick={() => setPane('notes')}>
            Notes
            {application.notes.trim() && (
              <span className="app-tab-dot" title="This position has notes" aria-label="(has notes)" />
            )}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={pane === 'description'}
            onClick={() => setPane('description')}
          >
            Description
          </button>
          <a href={application.job.link} target="_blank" rel="noreferrer" title={`Open the job offer: ${application.job.link}`}>
            Link <ExternalLink size={13} aria-hidden="true" />
          </a>
        </div>
        {/* Mounted once opened and kept while other tabs show (say, the description while
            writing the summary), so a text being edited survives. */}
        {cvSeen && (
          <div hidden={pane !== 'cv'}>
            <CvSettingsPane application={application} onChange={onChange} />
          </div>
        )}
        {/* Kept mounted while other tabs show, so an unsaved draft survives. */}
        <div hidden={pane !== 'notes'} role="tabpanel">
          <NotesPane application={application} onChange={onChange} />
        </div>
        {pane === 'recommendation' && (
          <div className="app-recommendation" role="tabpanel">
            <dl className="offer-facts">
              <CareerGrowth application={application} leads={false} onChange={onChange} />
            </dl>
          </div>
        )}
        {pane === 'description' && (
          <div className="job-desc app-description" role="tabpanel">
            {description === undefined ? (
              <span className="spinner" aria-hidden="true" />
            ) : description ? (
              <pre className="description">{description}</pre>
            ) : (
              <p className="muted">No parsed description.</p>
            )}
          </div>
        )}
        {/* Kept mounted while the description shows, so drafts of planned rounds survive. */}
        <div hidden={pane !== 'history'} role="tabpanel" aria-labelledby={`app-history-${application.id}`}>
        <datalist id={ROUND_TYPES_ID}>
          {ROUND_TYPES.map((t) => (
            <option key={t} value={t} />
          ))}
        </datalist>
        <ol
          ref={timeline}
          className={`iv-stepper app-timeline${final && status ? ` ${status.key.toLowerCase()}` : ''}`}
        >
          {history.map((event, i) => (
            <EventRow
              key={`${event.id}:${event.occurred_at}:${event.note}:${event.status.key}:${event.title}:${event.duration_minutes}`}
              application={application}
              event={event}
              name={eventName(event)}
              roundName={held.includes(event) ? `Round ${held.indexOf(event) + 1}` : undefined}
              current={!upcoming && i === history.length - 1}
              panel={roundsDone && i === history.length - 1}
              statuses={statuses}
              onChange={onChange}
              onRemoved={onRemoved}
            />
          ))}
          {application.planned_events.map((event, i) => (
            <PlannedEventRow
              // Remounted (fresh field drafts) whenever the stored round changes.
              key={`${event.id}:${event.title}:${event.note}:${event.occurred_at}:${event.duration_minutes}`}
              application={application}
              event={event}
              index={held.length + i}
              current={upcoming && i === 0}
              lastHeld={held[held.length - 1]}
              drag={roundDrag(event.id, i)}
              onChange={onChange}
            />
          ))}
          {roundsDone && <OutcomeRow application={application} statuses={statuses} onChange={onChange} />}
        </ol>
        {reordering.error && <p className="error">{reordering.error}</p>}
        {status?.key === OFFER_STATUS ? (
          <OfferBox
            key={application.start_date ?? ''}
            application={application}
            onChange={onChange}
            onAccepted={onAccepted}
          />
        ) : status?.key === ACCEPTED_STATUS ? (
          <p className="app-accepted">
            <span>Offer accepted{application.start_date ? `, starting ${formatDay(application.start_date)}` : ''}.</span>
            {application.work_history_id != null ? (
              <a href={pageHref('work-history', application.work_history_id)}>View in My Career</a>
            ) : (
              <span className="muted">Its My Career entry was deleted.</span>
            )}
          </p>
        ) : status?.key === DECLINED_STATUS ? (
          <p className="app-declined">
            <strong>Offer declined.</strong> Remove the “Declined” state to reopen the offer.
          </p>
        ) : final ? (
          <p className="muted app-final-hint">{status?.label} is final — remove that state to record new ones.</p>
        ) : null}
        </div>
      </section>
    </div>
  )
}
