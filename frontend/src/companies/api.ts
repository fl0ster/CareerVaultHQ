const API = '/api/companies'

export type Company = {
  /** Deterministic key of the name, e.g. "cd-projekt-red" (the same in every job feed). */
  id: string
  name: string
  notes: string
  tag: string | null
  /** Its jobs are kept out of the jobs inbox ("To decide"). */
  filtered_out: boolean
  created_at: string
  updated_at: string
  job_count: number
}

export type CompanyJob = {
  job_id: number
  parse_result_id: number
  link: string
  source: string
  title: string | null
  parsed_at: string
}

export type CompanyDetail = Company & {
  jobs: CompanyJob[]
}

/** A company proposed for a typed name. */
export type CompanySuggestion = Pick<Company, 'id' | 'name' | 'tag'> & {
  /** The text typed names this very company, if spelled differently. */
  exact: boolean
}

async function parse<T>(res: Response): Promise<T> {
  if (res.ok) return (await res.json()) as T
  let message = `HTTP ${res.status}`
  try {
    const detail = (await res.json())?.detail
    if (typeof detail === 'string') message = detail
  } catch {
    // keep the status message
  }
  throw new Error(message)
}

export function getCompany(id: string, jobsLimit = 20, signal?: AbortSignal): Promise<CompanyDetail> {
  return fetch(`${API}/${encodeURIComponent(id)}?jobs_limit=${jobsLimit}`, { signal }).then((res) => parse<CompanyDetail>(res))
}

/** The companies `text` may name, the closest first; without it, those dealt with first. */
export function suggestCompanies(text: string, signal?: AbortSignal): Promise<CompanySuggestion[]> {
  return fetch(`${API}?${new URLSearchParams({ q: text })}`, { signal }).then((res) => parse<CompanySuggestion[]>(res))
}

/** Changes only the fields given; ``tag: null`` clears the tag. */
export function updateCompany(
  id: string,
  changes: { notes?: string; tag?: string | null; filtered_out?: boolean },
): Promise<Company> {
  return fetch(`${API}/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(changes),
  }).then((res) => parse<Company>(res))
}

export function updateCompanyNotes(id: string, notes: string): Promise<Company> {
  return updateCompany(id, { notes })
}
