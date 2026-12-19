import { type FormEvent, useEffect, useRef, useState } from 'react'
import { ArrowRightLeft, Plus, X } from 'lucide-react'
import '../jobs/jobs.css'
import '../applications/applications.css'
import { formatDay } from '../applications/api.ts'
import WorkModeSwitch from '../applications/WorkModeSwitch.tsx'
import PlacePicker from '../places/PlacePicker.tsx'
import DateTimePicker from '../shell/DateTimePicker.tsx'
import type { WorkHistoryEntry, WorkHistoryInput } from './api.ts'
import { type Draft, draftError, draftReady, nextRoleDraft, toDraft, toInput, withKind } from './draft.ts'
import { KINDS } from './kinds.ts'
import KindSwitch from './KindSwitch.tsx'
import { dayBefore, predecessorCandidate } from './tenure.ts'

const EMPTY: Draft = toDraft()

type TextField = 'role' | 'employer' | 'tech' | 'context'

/**
 * Floating "add" button in the bottom-right corner that morphs into a Gmail-style compose
 * window, like the one for adding jobs. It adds a position, an education entry or a
 * certificate (the switch at the top) or, with `roleChange`, the next role at the employer of an
 * open one. Clicking outside minimises it back into the button; the draft is kept.
 */
export default function AddPositionComposer({
  roleChange,
  onSubmit,
}: {
  /** The role left for the one to add, and the whole career, to find the role it continues. */
  roleChange?: { from: WorkHistoryEntry; entries: WorkHistoryEntry[] }
  onSubmit: (input: WorkHistoryInput) => Promise<void>
}) {
  const [open, setOpen] = useState(false)
  // Null until something is typed: until then a role change follows the role it starts from.
  const [typed, setTyped] = useState<Draft | null>(null)
  const seed = roleChange ? nextRoleDraft(roleChange.from) : EMPTY
  const draft = { ...(typed ?? seed), ...(roleChange && { employer: seed.employer }) }
  const setDraft = (change: (d: Draft) => Draft) => setTyped(change(draft))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const rootRef = useRef<HTMLDivElement>(null)
  const roleRef = useRef<HTMLInputElement>(null)
  const info = KINDS[draft.kind]
  const previous = roleChange ? predecessorCandidate(roleChange.entries, draft) : null

  useEffect(() => {
    if (!open) return
    const onPointer = (e: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      // The first Escape closes an open calendar, not the window under it.
      if (e.key === 'Escape' && !rootRef.current?.querySelector(':popover-open')) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey)
    const focus = window.setTimeout(() => roleRef.current?.focus(), 180)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      document.removeEventListener('keydown', onKey)
      window.clearTimeout(focus)
    }
  }, [open])

  const set = (key: TextField) => (e: { target: { value: string } }) =>
    setDraft((d) => ({ ...d, [key]: e.target.value }))

  const ready = draftReady(draft)

  // Keeps the kind: several certificates or degrees are often added in a row.
  const reset = () => setTyped(roleChange ? null : withKind(EMPTY, draft.kind))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!ready || saving) return
    const invalid = draftError(draft)
    if (invalid) {
      setError(invalid)
      return
    }
    setSaving(true)
    setError(null)
    try {
      // Without an earlier role at the employer there is nothing to continue.
      await onSubmit(toInput(previous ? draft : { ...draft, transition: '' }))
      reset()
      setOpen(false)
    } catch (err) {
      setError(String(err instanceof Error ? err.message : err))
    } finally {
      setSaving(false)
    }
  }

  const hasDraft =
    draft.work_mode !== seed.work_mode ||
    Object.entries(draft).some(
      ([key, v]) =>
        typeof v === 'string' && key !== 'kind' && key !== 'work_mode' && v.trim() !== seed[key as keyof Draft],
    )
  const point = draft.kind === 'certificate' && draft.current

  const what = roleChange ? 'role change' : info.noun
  const hint = roleChange
    ? `Moved to another role at ${seed.employer}? Add it here.`
    : 'Add a position, education or certificate'

  return (
    <div
      ref={rootRef}
      className={`add-job add-position${roleChange ? ' role-change' : ''}${open ? ' open' : ''}`}
    >
      <button
        type="button"
        className="add-job-fab"
        onClick={() => setOpen(true)}
        aria-label={roleChange ? undefined : hint}
        title={hasDraft ? `Continue adding ${what} (draft)` : hint}
        tabIndex={open ? -1 : 0}
      >
        {roleChange ? (
          <>
            <ArrowRightLeft size={18} aria-hidden="true" /> Role change
          </>
        ) : (
          <Plus size={24} aria-hidden="true" />
        )}
        {hasDraft && <span className="add-job-dot" aria-hidden="true" />}
      </button>

      <form className="add-job-panel" onSubmit={submit} aria-hidden={!open} inert={!open}>
        <header className="add-job-head">
          <span>{roleChange ? `Role change at ${seed.employer}` : `New ${info.noun}`}</span>
          <button type="button" className="add-job-close" onClick={() => setOpen(false)} aria-label="Minimise">
            <X size={16} aria-hidden="true" />
          </button>
        </header>
        {!roleChange && (
          <KindSwitch
            className="compact"
            value={draft.kind}
            onChange={(kind) => setDraft((d) => withKind(d, kind))}
          />
        )}
        {previous && (
          <p className="add-position-continues">
            Continues <strong>{previous.role}</strong>
            {previous.date_end === null && draft.date_start
              ? `, which ends on ${formatDay(dayBefore(draft.date_start))}`
              : ''}
          </p>
        )}
        <input
          ref={roleRef}
          placeholder={info.titlePlaceholder}
          aria-label={info.title}
          value={draft.role}
          onChange={set('role')}
          required
        />
        {/* A role change is at the employer in the title. */}
        {!roleChange && (
          <input
            placeholder={info.organisationPlaceholder}
            aria-label={info.organisation}
            value={draft.employer}
            onChange={set('employer')}
            required={info.organisationRequired}
          />
        )}
        {info.showLocation && (
          <div className="add-position-place">
            <PlacePicker
              city={draft.location}
              country={draft.country}
              label="Location"
              onChange={({ city, country }) => setDraft((d) => ({ ...d, location: city, country }))}
            />
            {info.showWorkMode && (
              <WorkModeSwitch
                value={draft.work_mode}
                onPick={(mode) => setDraft((d) => ({ ...d, work_mode: mode === d.work_mode ? null : mode }))}
              />
            )}
          </div>
        )}
        <div className="add-position-dates">
          {/* Not labels: a click in the calendar would press the date it opened from. */}
          <div className="add-position-date">
            <span>{point ? 'Date' : 'Start'}</span>
            <DateTimePicker
              dateOnly
              value={draft.date_start}
              max={(!draft.current && draft.date_end) || undefined}
              text={draft.date_start ? formatDay(draft.date_start) : 'Pick a date'}
              label={point ? 'Date' : 'Start date'}
              onChange={(date_start) => setDraft((d) => ({ ...d, date_start }))}
            />
          </div>
          {!point && (
            <div className="add-position-date">
              <span>End</span>
              <DateTimePicker
                dateOnly
                value={draft.current ? '' : draft.date_end}
                min={draft.date_start || undefined}
                text={draft.current ? 'present' : draft.date_end ? formatDay(draft.date_end) : 'Pick a date'}
                label="End date"
                clearable
                disabled={draft.current}
                onChange={(date_end) => setDraft((d) => ({ ...d, date_end }))}
              />
            </div>
          )}
          <label className="add-position-current">
            <input
              type="checkbox"
              checked={draft.current}
              onChange={(e) => setDraft((d) => ({ ...d, current: e.target.checked }))}
            />
            {info.openEndedShort}
          </label>
        </div>
        {info.showTech && (
          <input placeholder="Skills, comma separated" value={draft.tech} onChange={set('tech')} />
        )}
        <textarea placeholder={info.contextPlaceholder} value={draft.context} onChange={set('context')} />
        {error && <p className="error">{error}</p>}
        <footer className="add-job-foot">
          <button type="submit" disabled={saving || !ready}>
            {saving ? 'Adding…' : `Add ${what}`}
          </button>
          {hasDraft && (
            <button
              type="button"
              className="secondary small"
              onClick={() => {
                reset()
                setError(null)
              }}
            >
              Discard
            </button>
          )}
        </footer>
      </form>
    </div>
  )
}
