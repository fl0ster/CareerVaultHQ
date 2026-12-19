import type { Salary, WorkMode } from '../applications/api.ts'

const API = '/api/jobs'

/** Fired on `window` when a job leaves or enters the inbox here (a decision, a re-score, a
 * manually added job that finished processing), so the menu badge refreshes right away. */
export const JOBS_CHANGED = 'jobs:changed'

export function notifyJobsChanged() {
  window.dispatchEvent(new Event(JOBS_CHANGED))
}

export type JobEvaluation = {
  id: number
  candidate_profile_id: number
  match_probability: number
  /** Match mapped onto [-1, 1] around the backend relevance threshold: 0 at the
   * threshold, positive above it. For display only. */
  relevance: number
  model: string | null
  /** Scored against a profile built from an earlier work history; `jobsApi.rescore` scores
   * it against the latest one. */
  outdated: boolean
  /** Stored explanation of the score, once generated (`jobsApi.explain`). */
  explanation: string | null
  /** Career-growth level (0-4) the job was scored with; null for scores made before the setting existed. */
  growth_reach: number | null
  /** The job's work mode is unchecked in the personal details: kept out of the inbox. */
  work_mode_excluded: boolean
  /** The posting does not accept candidates from the country in the personal details: still
   * scored, but kept out of the inbox. */
  location_excluded: boolean
  created_at: string
}

export type EvaluatedJob = {
  id: number
  link: string
  source: string
  scrape_run_id: number | null
  has_html: boolean
  title: string | null
  company: string | null
  company_id: string | null
  company_tag: string | null
  /** The company is filtered out: the job never enters the inbox ("To decide"). */
  company_filtered_out?: boolean
  parsed_at: string
  /** When the job was found (or added by hand). */
  found_at: string
  evaluation: JobEvaluation
  /** Set when an application was already created for this job. */
  application_id: number | null
  /** The user's call on the Jobs tab; `null` while undecided. */
  decision: JobDecision | null
  /** Salary found by parsing the job, `null` when none was found. */
  salary: Salary | null
  /** `remote` / `hybrid` / `office` found by parsing the job, if any. */
  work_mode: WorkMode | null
}

export type JobDecision = 'accepted' | 'rejected'

/** Undecided relevant jobs, oldest job first (new ones land at the bottom). */
export type JobInbox = {
  items: EvaluatedJob[]
  count: number
  candidate_profile_id: number | null
  /** Profiles built from the current work history: a score made against any other one is
   * outdated. Used to refresh rows loaded before the work history changed. */
  current_profile_ids: number[]
}

/** Every other evaluated job, newest job first (keyset-paginated by job id). */
export type JobFeedPage = {
  items: EvaluatedJob[]
  has_more: boolean
  candidate_profile_id: number | null
}

export type FeedParams = {
  /** Job id: return older rows. */
  before?: number
  /** Evaluation id (polling): jobs whose newest score is newer than it, oldest score first —
   * newly scored and re-scored jobs alike, whatever their job id. */
  scored_after?: number
  limit?: number
  /** Search term: every evaluated job (inbox included) whose title or company contains it. */
  q?: string
}

export type EvaluatedJobDetail = Omit<EvaluatedJob, 'evaluation'> & {
  description: string | null
  /** Skills (tools, methods, technologies) the description names, as written in it; `[]` when none were detected. */
  technologies: string[]
  evaluation: JobEvaluation | null
}

type Exclusion = Pick<JobEvaluation, 'relevance' | 'work_mode_excluded' | 'location_excluded'>

/** Kept out of the inbox by the job-matching settings (work mode or location), whatever its score. */
export function isExcluded(evaluation: Omit<Exclusion, 'relevance'>): boolean {
  return evaluation.work_mode_excluded || evaluation.location_excluded
}

/** Highlighted on the jobs list (strictly above the relevance threshold, of an accepted work mode and location). */
export function isHighlighted(evaluation: Exclusion): boolean {
  return evaluation.relevance > 0 && !isExcluded(evaluation)
}

/** At or above the relevance threshold and of an accepted work mode and location: an application can be created for it. */
export function isRelevant(evaluation: Exclusion): boolean {
  return evaluation.relevance >= 0 && !isExcluded(evaluation)
}

export async function parse<T>(res: Response): Promise<T> {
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

export type ScoreExplanation = {
  job_id: number
  evaluation_id: number
  explanation: string
}

export type ManualJobInput = {
  title: string
  company: string
  link: string
  description: string
}

/** Parse status of a manually added job. */
export type ManualJobStatus = {
  job_id: number
  status: 'NOT_STARTED' | 'COMPLETED' | 'FAILED'
  error: string | null
}

/** Form fields parsed from a job link; `source` is the scraper used (`null`: generic parser). */
export type ManualJobImport = {
  title: string
  company: string
  description: string
  source: string | null
}

export const jobsApi = {
  /** Fetch and parse the page at `link` into form fields. Stores nothing on the server. */
  importManual: (link: string, signal?: AbortSignal) =>
    fetch(`${API}/manual/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ link }),
      signal,
    }).then((r) => parse<ManualJobImport>(r)),
  addManual:(input: ManualJobInput) =>
    fetch(`${API}/manual`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
    }).then((r) => parse<ManualJobStatus>(r)),
  manualStatus: (jobId: number) => fetch(`${API}/manual/${jobId}`).then((r) => parse<ManualJobStatus>(r)),
  inbox: (signal?: AbortSignal) => fetch(`${API}/inbox`, { signal }).then((r) => parse<JobInbox>(r)),
  feed: ({ before, scored_after, limit, q }: FeedParams, signal?: AbortSignal) => {
    const params = new URLSearchParams()
    if (before !== undefined) params.set('before', String(before))
    if (scored_after !== undefined) params.set('scored_after', String(scored_after))
    if (limit !== undefined) params.set('limit', String(limit))
    if (q) params.set('q', q)
    return fetch(`${API}/feed?${params}`, { signal }).then((r) => parse<JobFeedPage>(r))
  },
  decide: (id: number, decision: JobDecision) =>
    fetch(`${API}/${id}/decision`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision }),
    }).then((r) => parse<EvaluatedJobDetail>(r)),
  /** Forget the decision (undo). An application made from the job is not touched. */
  clearDecision: (id: number) =>
    fetch(`${API}/${id}/decision`, { method: 'DELETE' }).then((r) => parse<EvaluatedJobDetail>(r)),
  get:(id: number, signal?: AbortSignal) => fetch(`${API}/${id}`, { signal }).then((r) => parse<EvaluatedJobDetail>(r)),
  /** Enqueue scoring the job against the latest profile; poll `get` until it is not outdated.
   * A 409 (already scored against the latest profile) resolves too: there is nothing to wait for. */
  rescore: (id: number) =>
    fetch(`${API}/${id}/rescore`, { method: 'POST' }).then((r) => (r.status === 409 ? undefined : parse<void>(r))),
  /** Re-score the newest 50 jobs with the current matching settings; scores made earlier
   * with the same settings are reused. Resolves with the queued worker job id and the ids of
   * the jobs it re-scores. */
  rescoreRecent: () =>
    fetch(`${API}/rescore-recent`, { method: 'POST' }).then((r) => parse<{ rq_job_id: string; job_ids: number[] }>(r)),
  /** A few sentences on why the job's (current) score is what it is. Generated by the LLM
   * on the first request and stored with the score, so later requests answer at once. */
  explain: (id: number, signal?: AbortSignal) =>
    fetch(`${API}/${id}/explanation`, { method: 'POST', signal }).then((r) => parse<ScoreExplanation>(r)),
  /** Whether the posting's site allows showing it in an iframe. */
  embeddable: (id: number, signal?: AbortSignal) =>
    fetch(`${API}/${id}/embeddable`, { signal }).then((r) => parse<{ embeddable: boolean }>(r)),
  raw: (id: number) => fetch(`${API}/raw/${id}`).then((r) => parse<{ html: string | null }>(r)),
}
