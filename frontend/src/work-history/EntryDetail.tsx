import { ArrowLeft, BookOpen, EyeOff, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import '../jobs/jobs.css'
import '../applications/applications.css'
import '../cv/cv.css'
import '../shell/sheet.css'
import { pageHref } from '../shell/nav.ts'
import { useSaveState } from '../shell/useSaveState.ts'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import { formatDay } from '../applications/api.ts'
import type { WorkHistoryEntry, WorkHistoryInput } from './api.ts'
import AddPositionComposer from './AddPositionComposer.tsx'
import {
  ContextSheet,
  KindPill,
  LocationField,
  OffCvField,
  OrganisationField,
  PeriodField,
  RoleTitle,
  SaveError,
  TechField,
  WorkModeField,
} from './EntryFields.tsx'
import { isPoint, KINDS } from './kinds.ts'
import { linkedTransition, TRANSITIONS } from './tenure.ts'
import { type Bar, formatDuration, formatMonth, monthIndex, todayIndex } from './timeline-model.ts'

/** The organisation of an entry: a position's employer as the company pill (tag picker, stats,
 * and the name opens the company popup); an institution or issuer as text. */
export function Organisation({
  entry,
  onOpenCompany,
}: {
  entry: WorkHistoryEntry
  onOpenCompany: (companyId: string) => void
}) {
  if (!entry.employer) return null
  if (entry.kind !== 'job') return <span className="wh-org">{entry.employer}</span>
  if (entry.company_id != null) {
    return (
      <span className="wh-org">
        <CompanyTagBadge
          companyId={entry.company_id}
          tag={entry.company_tag}
          name={entry.employer}
          onOpenCompany={onOpenCompany}
        />
      </span>
    )
  }
  return (
    <span className="wh-org">
      <span className="badge company-tag none wh-org-plain" title="Not among the known companies">
        {entry.employer}
      </span>
    </span>
  )
}

/** Marks an entry kept out of generated CVs (it still counts toward job scoring). */
export function OffCvBadge() {
  return (
    <span
      className="badge wh-off-cv"
      title="Kept out of your CVs: never listed on a generated CV. It still counts toward job scoring and the skills match."
    >
      <EyeOff size={12} aria-hidden="true" />
      Not on CV
    </span>
  )
}

/** "Mar 2021 – present · 3 yrs 2 mos", "Issued Jun 2020", "Starts 1 Jan 2027". */
export function EntryPeriod({ entry, bar }: { entry: WorkHistoryEntry; bar: Bar | undefined }) {
  if (entry.pending) {
    return (
      <span>
        Starts {formatDay(entry.date_start)}
        {entry.date_end ? ` – ${formatMonth(entry.date_end)}` : ''}
      </span>
    )
  }
  if (isPoint(entry)) return <span>Issued {formatMonth(entry.date_start)}</span>
  return (
    <>
      <span>
        {formatMonth(entry.date_start)} – {entry.date_end ? formatMonth(entry.date_end) : 'present'}
      </span>
      {bar && <span>{formatDuration(bar.end - bar.start)}</span>}
    </>
  )
}

/** "Promoted from Software Engineer" on a role that continues `previous` at its employer. */
export function TransitionChip({ entry, previous }: { entry: WorkHistoryEntry; previous: WorkHistoryEntry }) {
  const transition = linkedTransition(entry)
  if (!transition) return null
  const { icon: Icon, from } = TRANSITIONS[transition]
  return (
    <span className={`wh-transition-chip ${transition}`}>
      <Icon size={13} aria-hidden="true" />
      {from} <strong>{previous.role}</strong>
    </span>
  )
}

/** "Jan 2019 – Feb 2022" */
function period(entry: WorkHistoryEntry): string {
  return `${formatMonth(entry.date_start)} – ${entry.date_end ? formatMonth(entry.date_end) : 'present'}`
}

/** Every role held at the employer of the open one (oldest first), each opening its details. */
function Progression({ roles, current, onOpen }: { roles: WorkHistoryEntry[]; current: number; onOpen: (id: number) => void }) {
  const last = roles[roles.length - 1]
  const months =
    (last.date_end ? monthIndex(last.date_end) + 1 : Math.max(todayIndex(), monthIndex(last.date_start) + 1)) -
    monthIndex(roles[0].date_start)
  return (
    <section className="app-section wh-progression" aria-label={`Roles at ${last.employer}`}>
      <h3>
        Roles here <span>{formatDuration(months)} in {roles.length} roles</span>
      </h3>
      <ol>
        {roles.map((role) => {
          const transition = linkedTransition(role)
          const Step = transition ? TRANSITIONS[transition].icon : null
          return (
            <li key={role.id} className={role.id === current ? 'current' : undefined}>
              {Step && (
                <span className="wh-progression-step" title={TRANSITIONS[transition!].label}>
                  <Step size={12} aria-hidden="true" />
                </span>
              )}
              <button
                type="button"
                onClick={() => onOpen(role.id)}
                aria-current={role.id === current || undefined}
                disabled={role.id === current}
              >
                <strong>{role.role}</strong>
                <small>{period(role)}</small>
              </button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

export function PrefillStatus({ entry }: { entry: WorkHistoryEntry }) {
  if (entry.prefill_state === 'queued') {
    return (
      <p className="wh-prefill" role="status">
        <span className="spinner" aria-hidden="true" /> Filling in the details from the application…
      </p>
    )
  }
  if (entry.prefill_state === 'failed') {
    return <p className="wh-prefill failed">Could not fill in the details from the application. Edit them by hand.</p>
  }
  return null
}

const editable = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || !!target.closest('.wh-tl'))

type Props = {
  entry: WorkHistoryEntry
  bar: Bar | undefined
  /** The roles held at the entry's employer, oldest first (just the entry when it stands alone). */
  tenure: WorkHistoryEntry[]
  /** The whole career, for the role change form. */
  entries: WorkHistoryEntry[]
  /** The neighbouring entries in the list: newer (above) and older (below). */
  newer: WorkHistoryEntry | null
  older: WorkHistoryEntry | null
  onOpen: (id: number) => void
  onOpenCompany: (companyId: string) => void
  onBack: () => void
  /** Saves the given fields. */
  onUpdate: (changes: Partial<WorkHistoryInput>) => Promise<void>
  /** Adds a role change at the entry's employer (and opens it). */
  onAddNext: (input: WorkHistoryInput) => Promise<void>
  onDelete: () => void
}

/** The details of one career entry, shown under the timeline in place of the list. Laid out like
 * the application view: its text on the sheet, its facts in a narrow column left of it (under it on
 * small screens). Everything is edited where it stands (EntryFields). */
export default function EntryDetail({
  entry,
  bar,
  tenure,
  entries,
  newer,
  older,
  onOpen,
  onOpenCompany,
  onBack,
  onUpdate,
  onAddNext,
  onDelete,
}: Props) {
  const info = KINDS[entry.kind]
  const filling = entry.prefill_state === 'queued'
  const previous = tenure.find((role) => role.id === entry.previous_role_id)
  const isLatestRole = entry.kind === 'job' && tenure[tenure.length - 1].id === entry.id
  const field = { entry, locked: filling, onSave: onUpdate }
  // The role, the type and the dates share the header, so its heading shows the saves of them all.
  const { state, track } = useSaveState()
  const [headerError, setHeaderError] = useState<string | null>(null)
  const headerField = {
    ...field,
    onSave: (changes: Partial<WorkHistoryInput>) => track(onUpdate(changes)),
    onError: setHeaderError,
  }

  // ← / → step to the older / newer entry (not while typing or on the timeline, which steps itself).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || editable(e.target)) return
      // The company popup, the form of a role change, or a calendar.
      if (document.querySelector('dialog[open], .add-job.open, .when-panel:popover-open')) return
      const to = e.key === 'ArrowLeft' ? older : e.key === 'ArrowRight' ? newer : null
      if (!to) return
      e.preventDefault()
      onOpen(to.id)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [newer, older, onOpen])

  return (
    <article className={`detail-view wh-detail kind-${entry.kind}${bar ? ` tone-${bar.tone}` : ''}`} aria-labelledby={`wh-entry-${entry.id}`}>
      <nav className="wh-detail-nav" aria-label="Career entries">
        <button type="button" className="secondary small detail-back" onClick={onBack}>
          <ArrowLeft size={15} aria-hidden="true" /> Back to career
        </button>
      </nav>

      <div className="detail-card wh-detail-card">
        <header className="wh-detail-head">
          <RoleTitle {...headerField} id={`wh-entry-${entry.id}`} state={state} />
          <div className="wh-meta">
            <Organisation entry={entry} onOpenCompany={onOpenCompany} />
            <KindPill {...headerField} />
            <PeriodField {...headerField} duration={bar && !entry.pending && !isPoint(entry) ? formatDuration(bar.end - bar.start) : null} />
            {entry.application_id != null && (
              <a className="wh-origin" href={pageHref('applications', entry.application_id)}>
                From an accepted offer
              </a>
            )}
            {entry.pending && (
              <span
                className="badge wh-pending"
                title="Not started yet: left out of your CVs and candidate profile until the start date."
              >
                Pending
              </span>
            )}
            {entry.exclude_from_cv && <OffCvBadge />}
            {previous && <TransitionChip entry={entry} previous={previous} />}
            {entry.kind === 'job' && (entry.journal_count > 0 || (entry.date_end === null && !entry.pending)) && (
              <a className="wh-journal-link" href={pageHref('employment', entry.id)}>
                <BookOpen size={13} aria-hidden="true" /> Work journal
                {entry.journal_count > 0
                  ? ` · ${entry.journal_count} note${entry.journal_count === 1 ? '' : 's'}`
                  : ''}
              </a>
            )}
          </div>
          <SaveError error={headerError} />
          <PrefillStatus entry={entry} />
        </header>

        <div className="app-detail">
          <div className="app-main">
            <ContextSheet {...field} />
          </div>
          <aside className="app-side" aria-label="Details">
            <OrganisationField {...field} previous={previous} />
            {info.showWorkMode ? <WorkModeField {...field} /> : info.showLocation && <LocationField {...field} />}
            {info.showTech && <TechField {...field} />}
            <OffCvField {...field} />
            {tenure.length > 1 && <Progression roles={tenure} current={entry.id} onOpen={onOpen} />}
            <button type="button" className="secondary danger wh-delete" onClick={onDelete}>
              <Trash2 size={16} aria-hidden="true" /> Delete {info.noun}
            </button>
          </aside>
        </div>
      </div>

      {/* A role change is added from the latest role at the employer. */}
      {isLatestRole && !filling && <AddPositionComposer roleChange={{ from: entry, entries }} onSubmit={onAddNext} />}
    </article>
  )
}
