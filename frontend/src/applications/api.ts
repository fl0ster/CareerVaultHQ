import { refreshCompanyApplicationStats } from '../companies/applicationStats.ts'
import type { CvOverrides, GeneratedCv, TailoredPlacement } from '../cv/api.ts'

const API = '/api/applications'

/** Fired on `window` whenever an application is created, changed or deleted, so the open
 * page and the menu badges can refresh. */
export const APPLICATIONS_CHANGED = 'applications:changed'

export function notifyApplicationsChanged() {
  window.dispatchEvent(new Event(APPLICATIONS_CHANGED))
}

export type ApplicationStatus = {
  id: number
  key: string
  label: string
  position: number
  /** Default next state (one click on the badge); null when there is none. */
  next_key: string | null
}

export type ApplicationEvent = {
  id: number
  status: ApplicationStatus
  note: string
  /** Kind of interview round ("Culture match", "Technical", ...). */
  title: string
  duration_minutes: number | null
  occurred_at: string
  /** `gmail` when the Gmail rejection monitor recorded the state automatically. */
  source: EventSource
  /** The INTERVIEW state that entered the interview stage; not a round. */
  stage_entry: boolean
  /** The round's prep sheet (planned rounds; it stays once the round is held); null when never made. */
  prep_sheet: PrepSheet | null
  /** The round is bookmarked: the side menu links to it. */
  bookmarked: boolean
  created_at: string
}

/** The LLM-made prep sheet of an interview round, made in the background: once by itself, then
 * only on request. */
export type PrepSheet = {
  status: 'queued' | 'done' | 'failed'
  /** The round type the current `text` was made for. */
  round_type: string | null
  /** Markdown (### sections, **bold**, _italic_, lists, links to journal notes); kept while a
   * new sheet is queued or after one failed. */
  text: string | null
  /** The user changed `text` since it was made (possible in earlier versions). */
  edited: boolean
  /** A new sheet is being made, which will drop every edit: until then none is taken. Not while only the
   * "Watch out for" part is being added. */
  replacing: boolean
  /** What it was made from; null for a sheet made before that was recorded. */
  sources: { cv_lines: number; posting: boolean; journal_notes: number } | null
  /** What is different since it was made: the round's type or a record it was made from.
   * `unknown` for a sheet made before that was recorded; empty while it is up to date, and when
   * it cannot be made again (a held round, a closed application). */
  changed: ('round' | 'cv' | 'posting' | 'history' | 'journal' | 'unknown')[]
  /** The user's own answers to the questions in `text`, by question; shown instead of its. Also their
   * wording of those to ask, when stored by an earlier version. */
  answers: Record<string, string>
  /** The user's own wording of the questions in `text`, by the original; empty for one they removed. */
  questions: Record<string, string>
  own_questions: OwnQuestion[]
  /** Why the last attempt failed. */
  error: string | null
  generated_at: string | null
}

/** A question the user added to a prep sheet: to the likely ones, to those about the CV, or to those
 * to ask the interviewers (no answer). */
export type OwnQuestion = { id: string; section: 'likely' | 'probes' | 'ask'; question: string; answer: string }

export type EventSource = 'manual' | 'gmail'

/** The state was recorded by an automation rather than by hand. */
export function isAutoEvent(event: { source?: EventSource } | null | undefined): boolean {
  return event?.source === 'gmail'
}

/** The latest held state of the application (its current state), if any. */
export function currentEvent(application: Application): ApplicationEvent | undefined {
  return application.events[application.events.length - 1]
}

/** An interview round planned but not held yet; `occurred_at` is its optional schedule. */
export type PlannedRound = Omit<ApplicationEvent, 'occurred_at'> & { occurred_at: string | null }

/** Where a job is; either may be blank, and `city` may name several. */
export type JobLocation = { city: string; country: string }

export type Application = {
  id: number
  notes: string
  created_at: string
  updated_at: string
  status: ApplicationStatus | null
  /** State history, oldest first (planned rounds left out). */
  events: ApplicationEvent[]
  /** Interview rounds planned but not held yet, in round order. */
  planned_events: PlannedRound[]
  job: {
    id: number
    title: string | null
    company: string | null
    /** Set when the company was resolved; its notes are shared by all its applications. */
    company_id: string | null
    company_notes: string | null
    company_tag: string | null
    link: string
    source: string
  }
  /** The job's newest score; `outdated` when made against an earlier work history. */
  evaluation: {
    id: number
    candidate_profile_id: number
    relevance: number
    outdated: boolean
    /** Stored explanation of the score, once generated (`jobsApi.explain`). */
    explanation: string | null
    /** Career-growth level (0-4) the job was scored with; null for scores made before the setting existed. */
    growth_reach: number | null
    /** The job's work mode is unchecked in the personal details. */
    work_mode_excluded: boolean
    /** The posting does not accept candidates from the country in the personal details. */
    location_excluded: boolean
  } | null
  cv: GeneratedCv | null
  /** Agreed start date of the offered position (`YYYY-MM-DD`), if known. */
  start_date: string | null
  /** The My Career entry created by accepting the offer. */
  work_history_id: number | null
  /** Salary found by parsing the job, if any. */
  parsed_salary: Salary | null
  /** Salary entered for this application, replacing `parsed_salary`. */
  salary_override: Salary | null
  /** Work mode found by parsing the job, if any. */
  parsed_work_mode: WorkMode | null
  /** Work mode entered for this application, replacing `parsed_work_mode`. */
  work_mode_override: WorkMode | null
  /** Where the job's description says it is, if it does. */
  parsed_location: JobLocation | null
  /** Location entered for this application, replacing `parsed_location`; blank when cleared. */
  location_override: JobLocation | null
  /** The user's edits to how this application's CV is generated (used by the next one). */
  cv_overrides: CvOverrides | null
  /** The job's skills split by whether the work history uses them; null when they were
   * not extracted (yet). */
  technologies: TechnologyMatch | null
  /** The LLM's assessment of the role as a career move, queued when the application is
   * opened without a current one or reaches OFFER; null when never assessed. */
  career_growth: CareerGrowth | null
  /** The application is bookmarked: the side menu links to it. */
  bookmarked: boolean
}

export type TechnologyMatch = {
  matched: string[]
  missing: string[]
}

export type CareerGrowth = {
  status: 'queued' | 'done' | 'failed'
  /** 1 (a step back) to 10 (a strong step up). */
  score: number | null
  /** "Strong step up", "Step up", "Sideways", "Step back" or
   *  "Overemployment opportunity" (a good second role held simultaneously). */
  verdict: string | null
  recommendation: string | null
  /** Why the last assessment failed. */
  error: string | null
  generated_at: string | null
  /** The result was made against an earlier work history. */
  outdated: boolean
}

/** The state that made the application an offer (its latest OFFER event), if any. */
export function offerEvent(application: Application): ApplicationEvent | undefined {
  return application.events.findLast((e) => e.status.key === OFFER_STATUS)
}

export type SalaryPeriod = 'hour' | 'day' | 'week' | 'month' | 'year'
export const SALARY_PERIODS: SalaryPeriod[] = ['hour', 'day', 'week', 'month', 'year']

export type Salary = {
  min: number | null
  max: number | null
  currency: string | null
  period: SalaryPeriod | null
  /** `true` gross, `false` net, `null` unknown. */
  gross: boolean | null
  /** The text a parsed salary was found in. */
  raw?: string | null
}

export type WorkMode = 'remote' | 'hybrid' | 'office'
export const WORK_MODES: { key: WorkMode; label: string }[] = [
  { key: 'remote', label: 'Remote' },
  { key: 'hybrid', label: 'Hybrid' },
  { key: 'office', label: 'Office' },
]

/** "15 000 – 20 000 PLN / month, gross"; empty without any amount. */
export function formatSalary(salary: Salary | null): string {
  if (!salary || (salary.min == null && salary.max == null)) return ''
  const n = (v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 2 })
  const amount =
    salary.min != null && salary.max != null && salary.min !== salary.max
      ? `${n(salary.min)} – ${n(salary.max)}`
      : salary.min != null && salary.max == null
        ? `from ${n(salary.min)}`
        : salary.min == null && salary.max != null
          ? `up to ${n(salary.max)}`
          : n(salary.min!)
  const head = [amount, salary.currency].filter(Boolean).join(' ')
  const tail = [salary.period ? `/ ${salary.period}` : '', salary.gross == null ? '' : salary.gross ? 'gross' : 'net']
  return [head + (tail[0] ? ` ${tail[0]}` : ''), tail[1]].filter(Boolean).join(', ')
}

export type ApplicationPage = {
  items: Application[]
  total: number
  offset: number
  limit: number
  has_more: boolean
}

export type CreateApplication = {
  job_evaluation_id: number
  status?: string | null
  status_note?: string
  notes?: string
}

export type EventInput = {
  status: string
  note?: string
  occurred_at?: string
}

export type EventUpdate = {
  status?: string
  note?: string
  /** `null` clears the schedule of a planned round. */
  occurred_at?: string | null
  title?: string
  duration_minutes?: number | null
  /** `false` marks a planned round as held. */
  planned?: false
  bookmarked?: boolean
}

/** The API stores UTC timestamps without an offset; read those as UTC, not local time. */
export function serverDate(value: string): Date {
  return new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(value) ? value : `${value}Z`)
}

/** Local `YYYY-MM-DDTHH:MM` for a server timestamp. */
export function toLocalInput(value: string | Date): string {
  const d = typeof value === 'string' ? serverDate(value) : value
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** A `YYYY-MM-DD` date (no time zone) for display, in the user's locale. */
export function formatDay(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString()
}

/** A day without a time is stored as its last second, which the picker's whole minutes never are:
 * it sorts after the day's other rounds and is upcoming until the day ends.
 * shortcut: seen from another time zone it shows with a time, store a flag if that matters. */
const DAY_ONLY = 'T23:59:59'

/** Only the day of `value` is known. */
export function isDayOnly(value: Date): boolean {
  return value.toTimeString().startsWith(DAY_ONLY.slice(1)) && value.getMilliseconds() === 0
}

/** The moment of a `DateTimePicker` value, `YYYY-MM-DDTHH:MM` or a day alone. */
export function whenDate(when: string): Date {
  return new Date(when.length === 10 ? when + DAY_ONLY : when)
}

/** The `DateTimePicker` value of a server timestamp; empty without one. */
export function toWhen(occurredAt: string | null): string {
  if (!occurredAt) return ''
  return toLocalInput(occurredAt).slice(0, isDayOnly(serverDate(occurredAt)) ? 10 : undefined)
}

/** The server timestamp of a `DateTimePicker` value; `null` when it is empty. */
export function fromWhen(when: string): string | null {
  return when ? whenDate(when).toISOString() : null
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

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

/** Passes a mutation's result through, refreshing what depends on the applications. */
function changed<T>(result: T): T {
  refreshCompanyApplicationStats()
  return result
}

export const applicationsApi = {
  statuses: (signal?: AbortSignal) =>
    fetch(`${API}/statuses`, { signal }).then((r) => parse<ApplicationStatus[]>(r)),
  list: (
    {
      offset = 0,
      limit = 50,
      status,
      excludeStatus,
      q,
    }: {
      offset?: number
      limit?: number
      status?: string
      excludeStatus?: string
      q?: string
    } = {},
    signal?: AbortSignal,
  ) => {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) })
    if (status) params.set('status', status)
    if (excludeStatus) params.set('exclude_status', excludeStatus)
    if (q) params.set('q', q)
    return fetch(`${API}?${params}`, { signal }).then((r) => parse<ApplicationPage>(r))
  },
  get: (id: number, signal?: AbortSignal) => fetch(`${API}/${id}`, { signal }).then((r) => parse<Application>(r)),
  create: (payload: CreateApplication) => fetch(API, json('POST', payload)).then((r) => parse<Application>(r)).then(changed),
  updateNotes: (id: number, notes: string) =>
    fetch(`${API}/${id}`, json('PATCH', { notes })).then((r) => parse<Application>(r)),
  setBookmarked: (id: number, bookmarked: boolean) =>
    fetch(`${API}/${id}`, json('PATCH', { bookmarked })).then((r) => parse<Application>(r)),
  /** Sets (or, with `null`, clears) the agreed start date of the offered position. */
  /** Overrides the parsed salary, work mode and/or location (`null` falls back to the parsed one). */
  setOverrides: (
    id: number,
    changes: {
      salary_override?: Salary | null
      work_mode_override?: WorkMode | null
      location_override?: JobLocation | null
    },
  ) =>
    fetch(`${API}/${id}`, json('PATCH', changes)).then((r) => parse<Application>(r)),
  /** Replaces (or, with `null`, removes) the edits the next CV is generated with. */
  setCvOverrides: (id: number, overrides: CvOverrides | null) =>
    fetch(`${API}/${id}`, json('PATCH', { cv_overrides: overrides })).then((r) => parse<Application>(r)),
  /** Queues the CV's tailoring step for a role moved to `placement`, ahead of the next CV:
   * its `cv_overrides.tailored` entry is `queued` until the worker stores the result. */
  tailorCvRole: (id: number, workHistoryId: number, placement: TailoredPlacement) =>
    fetch(`${API}/${id}/cv/tailor`, json('POST', { work_history_id: workHistoryId, placement })).then((r) =>
      parse<Application>(r),
    ),
  /** Queues the career-growth assessment of an application (again: this retries a failed or
   * outdated one). `ifNeeded` does nothing unless it has none or an outdated one: for asking
   * without the user, whose copy of the application may be out of date. */
  reassessCareerGrowth: (id: number, { ifNeeded = false } = {}) =>
    fetch(`${API}/${id}/career-growth${ifNeeded ? '?if_needed=true' : ''}`, { method: 'POST' }).then((r) => parse<Application>(r)),
  /** Queues the prep sheet of a planned interview round whose type is set; it replaces the
   * round's previous sheet once made. `ifMissing` at most adds its missing "Watch out for" when the round has (had) one:
   * for asking without the user, whose copy of the round may be out of date. */
  makePrepSheet: (id: number, eventId: number, { ifMissing = false } = {}) =>
    fetch(`${API}/${id}/events/${eventId}/prep-sheet${ifMissing ? '?if_missing=true' : ''}`, { method: 'POST' }).then((r) => parse<Application>(r)),
  /** Stores the user's own answer to a question of the prep sheet; an empty one goes back to the sheet's. */
  savePrepAnswer: (id: number, eventId: number, question: string, answer: string) =>
    fetch(`${API}/${id}/events/${eventId}/prep-sheet/answers`, json('PUT', { question, answer })).then((r) => parse<Application>(r)),
  /** Stores the user's wording of a question of the prep sheet (`question`, as its text has it); an empty one removes it. */
  savePrepQuestion: (id: number, eventId: number, question: string, wording: string) =>
    fetch(`${API}/${id}/events/${eventId}/prep-sheet/questions`, json('PUT', { question, wording })).then((r) => parse<Application>(r)),
  /** Adds or changes a question of the user's own (they pick its id); without a `question` it is removed. */
  saveOwnQuestion: (id: number, eventId: number, { id: questionId, ...question }: OwnQuestion) =>
    fetch(`${API}/${id}/events/${eventId}/prep-sheet/questions/${questionId}`, json('PUT', question)).then((r) =>
      parse<Application>(r),
    ),
  /** Accepts the offer: the application becomes `ACCEPTED` and the position is added to My
   * Career, starting on `startDate` (the stored `start_date` when omitted). */
  accept: (id: number, startDate?: string) =>
    fetch(`${API}/${id}/accept`, json('POST', startDate ? { start_date: startDate } : {}))
      .then((r) => parse<Application>(r))
      .then(changed),
  /** Declines the offer: the application becomes `DECLINED` (final), with `note` as the
   * reason. */
  decline: (id: number, note = '') =>
    fetch(`${API}/${id}/decline`, json('POST', { note }))
      .then((r) => parse<Application>(r))
      .then(changed),
  /** Sets the number of interview rounds (held + planned); 0 drops the planned ones. */
  setInterviewRounds: (id: number, rounds: number) =>
    fetch(`${API}/${id}`, json('PATCH', { interview_rounds: rounds }))
      .then((r) => parse<Application>(r))
      .then(changed),
  /** Puts the planned rounds in the order of `eventIds` (every planned round's id, once). */
  reorderPlanned: (id: number, eventIds: number[]) =>
    fetch(`${API}/${id}/planned-order`, json('PUT', { event_ids: eventIds }))
      .then((r) => parse<Application>(r))
      .then(changed),
  remove: (id: number) => fetch(`${API}/${id}`, { method: 'DELETE' }).then((r) => parse<void>(r)).then(changed),
  regenerateCv: (id: number) => fetch(`${API}/${id}/cv`, { method: 'POST' }).then((r) => parse<Application>(r)),
  addEvent: (id: number, event: EventInput) =>
    fetch(`${API}/${id}/events`, json('POST', event)).then((r) => parse<Application>(r)).then(changed),
  updateEvent: (id: number, eventId: number, event: EventUpdate) =>
    fetch(`${API}/${id}/events/${eventId}`, json('PATCH', event)).then((r) => parse<Application>(r)).then(changed),
  removeEvent: (id: number, eventId: number) =>
    fetch(`${API}/${id}/events/${eventId}`, { method: 'DELETE' }).then((r) => parse<Application>(r)).then(changed),
}

/** Recorded only when an application is created; it cannot be added, removed or switched to/from. */
export const INITIAL_ONLY_STATUS = 'SHORTLISTED'

/** Recorded at most once, and only straight after `INITIAL_ONLY_STATUS`. */
export const APPLIED_STATUS = 'APPLIED'

/** State of interview rounds; every one is a round, planned rounds always have it. */
export const INTERVIEW_STATUS = 'INTERVIEW'
export const OFFER_STATUS = 'OFFER'

/** The company turned the application down. */
export const REJECTED_STATUS = 'REJECTED'

/** The application was closed (final, like a rejection). */
export const CLOSED_STATUS = 'CLOSED'

/** The offer was accepted; only set by `applicationsApi.accept`, never picked as a state. */
export const ACCEPTED_STATUS = 'ACCEPTED'

/** The offer was declined; only set by `applicationsApi.decline`, never picked as a state. */
export const DECLINED_STATUS = 'DECLINED'

/**
 * States the user can pick for a new event (`current` = key of the current state) or, with
 * `current` omitted, for an edited one.
 */
export const pickableStatuses = (statuses: ApplicationStatus[], current?: string | null) =>
  statuses.filter(
    (s) =>
      s.key !== INITIAL_ONLY_STATUS &&
      s.key !== ACCEPTED_STATUS &&
      s.key !== DECLINED_STATUS &&
      (current === undefined ||
        s.key !== APPLIED_STATUS ||
        current === INITIAL_ONLY_STATUS ||
        // Back to Applied: every held round becomes planned again.
        current === INTERVIEW_STATUS),
  )

/** Terminal states: while one is current no new state can be added (removing it reopens). */
export const FINAL_STATUSES: readonly string[] = [
  OFFER_STATUS,
  ACCEPTED_STATUS,
  DECLINED_STATUS,
  REJECTED_STATUS,
  CLOSED_STATUS,
]

export const isFinalStatus = (status: ApplicationStatus | null | undefined) =>
  status != null && FINAL_STATUSES.includes(status.key)


export const MAX_INTERVIEW_ROUNDS = 20

/** The states shown in a status history: the stage entry (entering INTERVIEW before any round
 * is held) is left out, since no interview happened then. */
export const historyEvents = (app: Application) => app.events.filter((e) => !e.stage_entry)

/** Interview rounds already held, oldest first (the stage entry is not a round). */
export const heldRounds = (app: Application) =>
  app.events.filter((e) => e.status.key === INTERVIEW_STATUS && !e.stage_entry)

/** "1 h 30 min", "45 min"; empty without a duration. */
export function formatDuration(minutes: number | null): string {
  if (!minutes) return ''
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return [h ? `${h} h` : '', m ? `${m} min` : ''].filter(Boolean).join(' ')
}

/** Name of the round at `index` (0-based): its title, or "Round n". */
export const roundLabel = (round: { title: string }, index: number) => round.title || `Round ${index + 1}`

/** "round 2 (Technical)" for the next planned round, if there is one. Only once the application
 * is in the interview stage: recording INTERVIEW before that just enters the stage. */
export function nextRoundLabel(app: Application): string | undefined {
  const next = app.planned_events[0]
  if (!next || app.status?.key !== INTERVIEW_STATUS) return undefined
  return `round ${heldRounds(app).length + 1}${next.title ? ` (${next.title})` : ''}`
}
