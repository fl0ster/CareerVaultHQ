import type { WorkMode } from '../applications/api.ts'

const API = '/api/candidate-profile'

/** Labels of the career-growth slider stops (`growth_reach` 0-4), from current skills to reskilling. */
export const GROWTH_REACH_LABELS = [
  'Current skills only',
  'Close to current skills',
  'Balanced',
  'Transferable skills',
  'Open to reskilling',
] as const

export const DEFAULT_GROWTH_REACH = 2

export type CandidateProfile = {
  id: number
  content: string
  work_history_id: string | null
  created_at: string
  updated_at: string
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

export const candidateProfileApi = {
  latest: () => fetch(`${API}/latest`).then((r) => parse<CandidateProfile | null>(r)),
}

// --- Candidate details (printed on generated CVs) --------------------------------------

const DETAILS_API = '/api/candidate-details'

export type LanguageEntry = {
  language: string
  level: string
}

export type CandidateDetailsInput = {
  first_name: string
  last_name: string
  email: string
  phone: string
  website: string
  github: string
  linkedin: string
  location: string
  /** Country the candidate lives in; job scoring drops postings that only hire elsewhere. */
  country: string
  /** Career-growth slider for job scoring: 0 = roles matching the current skills exactly,
   * 4 = roles the experience transfers to (reskilling). Applies to newly scored jobs. */
  growth_reach: number
  /** Work modes the candidate accepts; jobs with another known work mode are scored 0. */
  work_modes: WorkMode[]
  /** Profile picture as an image `data:` URL; empty when none is set. */
  photo: string
  languages: LanguageEntry[]
}

export type CandidateDetails = CandidateDetailsInput & {
  id: number
  created_at: string
  updated_at: string
}

export const candidateDetailsApi = {
  get: (signal?: AbortSignal) => fetch(DETAILS_API, { signal }).then((r) => parse<CandidateDetails | null>(r)),
  save: (input: CandidateDetailsInput) =>
    fetch(DETAILS_API, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
    }).then((r) => parse<CandidateDetails>(r)),
}
