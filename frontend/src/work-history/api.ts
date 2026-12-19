import { type WorkMode, WORK_MODES } from '../applications/api.ts'

const API = '/api/work-history'

/** Fired after entries are added, changed or removed here, so the menu's setup progress and the career marks on company pills follow. */
export const WORK_HISTORY_CHANGED = 'work-history:changed'

function notifyChanged<T>(value: T): T {
  window.dispatchEvent(new Event(WORK_HISTORY_CHANGED))
  return value
}

/** Kind of career event: a position, an education entry or a certificate. */
export type EntryKind = 'job' | 'education' | 'certificate'

/** How a position continues the previous one at the same employer. */
export type Transition = 'promotion' | 'role_change'

export type WorkHistoryEntry = {
  id: number
  kind: EntryKind
  date_start: string
  /** Null: a current position / ongoing education, or a certificate without a duration. */
  date_end: string | null
  /** Employer, institution or issuer (may be blank except for a job). */
  employer: string
  /** Role, degree or certificate name. */
  role: string
  /** The city. */
  location: string | null
  /** By its English name (places/countries.ts). */
  country: string | null
  /** Positions only; null: not set. */
  work_mode: WorkMode | null
  tech: string[]
  context: string | null
  /** The application whose accepted offer created the entry. */
  application_id: number | null
  /** Starts in the future: left out of CVs and the candidate profile until then. */
  pending: boolean
  /** Filling the entry in from its application with the LLM; null for entries added by hand. */
  prefill_state: 'queued' | 'done' | 'failed' | null
  created_at: string
  updated_at: string
  /** The known company a position's employer matches (null for education and certificates). */
  company_id: string | null
  /** That company's tag. */
  company_tag: string | null
  /** A promotion or role change within the employer of the previous position (positions only). */
  transition: Transition | null
  /** The role a position with a `transition` continues: the latest earlier position at the same
   * employer; null when there is none (the role then stands on its own). */
  previous_role_id: number | null
  /** A position's description built from its work journal; used while `context` is blank. */
  journal_context: string | null
  /** The skills from its work journal; used while `tech` is empty. */
  journal_tech: string[]
  /** Notes in the position's work journal. */
  journal_count: number
  /** The day of the latest journal note (ISO date): the day it is dated, not when it was saved. */
  last_journal_on: string | null
  /** A current position without a journal note for a week. */
  journal_overdue: boolean
  /** Quick-log phrases the LLM drafted from the latest journal notes (the dashboard's pills). */
  journal_suggestions: string[]
  /** Days of the last week, ending today, with a journal note (ISO dates, oldest first); current positions only. */
  journal_recent_days: string[]
  /** Kept off generated CVs; still counts toward job scoring and the skills match. */
  exclude_from_cv: boolean
}

export type WorkHistoryInput = Omit<
  WorkHistoryEntry,
  | 'id'
  | 'application_id'
  | 'pending'
  | 'prefill_state'
  | 'created_at'
  | 'updated_at'
  | 'company_id'
  | 'company_tag'
  | 'previous_role_id'
  | 'journal_context'
  | 'journal_tech'
  | 'journal_count'
  | 'last_journal_on'
  | 'journal_overdue'
  | 'journal_suggestions'
  | 'journal_recent_days'
>

/** Shape of `GET /json`; dates are `Jan 2020` style, tech is comma separated. */
export type WorkHistoryExport = {
  /** Missing in older exports, which hold positions only. */
  kind?: EntryKind
  date_start: string
  date_end: string | null
  employer: string
  role: string
  location: string | null
  tech: string | string[]
  context: string | null
  /** Missing in older exports: a new employment. */
  transition?: Transition | null
  /** Missing in older exports: listed on CVs. */
  exclude_from_cv?: boolean
  /** Missing in older exports: read from a position's location. */
  work_mode?: WorkMode | null
  /** Missing in older exports: read from the location. */
  country?: string | null
}

async function parse<T>(res: Response): Promise<T> {
  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T
  let message = `HTTP ${res.status}`
  try {
    const body = await res.json()
    const detail = body?.detail
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail)) {
      message = detail
        .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join('.')}: ${d.msg}`)
        .join('; ')
    }
  } catch {
    /* non-JSON error body, keep the HTTP status message */
  }
  throw new Error(message)
}

export const workHistoryApi = {
  list: (signal?: AbortSignal) => fetch(API, { signal }).then((r) => parse<WorkHistoryEntry[]>(r)),
  create: (input: WorkHistoryInput) =>
    fetch(API, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
    })
      .then((r) => parse<WorkHistoryEntry>(r))
      .then(notifyChanged),
  /** Changes the given fields only. */
  update: (id: number, changes: Partial<WorkHistoryInput>) =>
    fetch(`${API}/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(changes),
    })
      .then((r) => parse<WorkHistoryEntry>(r))
      .then(notifyChanged),
  remove: (id: number) =>
    fetch(`${API}/${id}`, { method: 'DELETE' })
      .then((r) => parse<void>(r))
      .then(notifyChanged),
  exportJson: () => fetch(`${API}/json`).then((r) => parse<WorkHistoryExport[]>(r)),
  /** Merges into the existing entries (duplicates skipped), or replaces them all; returns the entries created. */
  importJson: (items: WorkHistoryExport[], replace: boolean) =>
    fetch(`${API}/json?replace=${replace}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(items),
    })
      .then((r) => parse<WorkHistoryEntry[]>(r))
      .then(notifyChanged),
}

/** One raw note of a position's work journal, kept exactly as written. */
export type JournalNote = {
  id: number
  /** The day the work happened (ISO date). */
  logged_on: string
  body: string
  created_at: string
  updated_at: string
}

/** The polished summary of one month of notes, generated lazily by the LLM. */
export type JournalMonth = {
  /** First day of the month (ISO date). */
  month: string
  /** Null until generated. */
  summary: string | null
  accomplishments: string[]
  tech: string[]
  generated_at: string | null
  /** The notes changed since the summary was generated (or it never was): the next refresh regenerates it. */
  stale: boolean
  /** No summary of the current notes passed the truthfulness check; tried again once the month's notes change. */
  failed: boolean
}

export type Journal = {
  role_id: number
  /** Newest first. */
  entries: JournalNote[]
  /** One per month with notes, newest first. */
  months: JournalMonth[]
  journal_context: string | null
  journal_tech: string[]
  /** The user's own description is used instead of `journal_context`. */
  context_overridden: boolean
  /** The user's own skills are used instead of `journal_tech`. */
  tech_overridden: boolean
  /** The description could not be built truthfully from the current summaries; tried again once the notes change. */
  context_failed: boolean
  /** Something needs regenerating: call `refresh`. */
  stale: boolean
  /** A refresh is queued or running on the worker: poll `get` until it is false. */
  refreshing: boolean
  /** What the last refresh could not regenerate (the previous version is kept). */
  warnings: string[]
}

const journalUrl = (roleId: number) => `${API}/${roleId}/journal`

export const journalApi = {
  get: (roleId: number, signal?: AbortSignal) => fetch(journalUrl(roleId), { signal }).then((r) => parse<Journal>(r)),
  /** Queues the regeneration of the stale summaries and description on the worker; poll `get` while `refreshing`. */
  refresh: (roleId: number) => fetch(`${journalUrl(roleId)}/refresh`, { method: 'POST' }).then((r) => parse<Journal>(r)),
  add: (roleId: number, body: string, loggedOn?: string) =>
    fetch(journalUrl(roleId), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ body, logged_on: loggedOn || null }),
    })
      .then((r) => parse<JournalNote>(r))
      .then(notifyChanged),
  update: (roleId: number, noteId: number, changes: { body?: string; logged_on?: string }) =>
    fetch(`${journalUrl(roleId)}/${noteId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(changes),
    })
      .then((r) => parse<JournalNote>(r))
      .then(notifyChanged),
  remove: (roleId: number, noteId: number) =>
    fetch(`${journalUrl(roleId)}/${noteId}`, { method: 'DELETE' })
      .then((r) => parse<void>(r))
      .then(notifyChanged),
}

/** Where a position was held, as CVs print it: "Kraków, Poland · Hybrid". */
export const placeOf = (e: WorkHistoryEntry) =>
  [[e.location, e.country].filter(Boolean).join(', '), WORK_MODES.find((m) => m.key === e.work_mode)?.label].filter(Boolean).join(' · ')

/** A position held now: started, with no end date (what the Employment tab and the dashboard's work log list). */
export const isCurrentPosition = (e: WorkHistoryEntry) => e.kind === 'job' && e.date_end === null && !e.pending

/** A day as an ISO date (YYYY-MM-DD) in local time. */
export const isoDay = (d: Date) => d.toLocaleDateString('en-CA')

/** Today as an ISO date in local time. */
export const today = () => isoDay(new Date())

/** The ISO date `days` after (negative: before) `isoDate`. */
export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00`)
  d.setDate(d.getDate() + days)
  return isoDay(d)
}

/** How long ago a day (ISO date, local) was: "today", "yesterday", "3 days ago", "2 weeks ago". */
export function daysAgo(isoDate: string, now: Date = new Date()): string {
  const day = new Date(`${isoDate}T00:00:00`)
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const days = Math.round((today.getTime() - day.getTime()) / 86_400_000)
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
  if (days < 7) return rtf.format(-Math.max(days, 0), 'day')
  if (days < 31) return rtf.format(-Math.floor(days / 7), 'week')
  if (days < 365) return rtf.format(-Math.floor(days / 30), 'month')
  return rtf.format(-Math.floor(days / 365), 'year')
}

/** A note from picked suggestion pills (as sentences) and free text. */
export function composeNote(picked: string[], extra: string): string {
  const sentences = picked.map((p) => (/[.!?]$/.test(p) ? p : `${p}.`))
  return [...sentences, extra.trim()].filter(Boolean).join(' ')
}
