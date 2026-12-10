import { createStore } from '../shell/store.ts'
import { parse } from './api.ts'

const API = '/api/job-categories'

/** A role category of the job feed (the job repository files every posting under one). */
export type JobCategory = {
  key: string
  label: string
  /** Postings the job repository holds in it; null when it could not be reached. */
  count: number | null
  /** Probability (0-1) that it fits the candidate's work history; null without one. */
  score: number | null
}

export type JobCategories = {
  /** Every category, in catalogue order. */
  categories: JobCategory[]
  /** The opted-in categories: only their jobs are pulled and scored. `null` = never chosen
   * (the Jobs page asks), `[]` = skipped (nothing is pulled). */
  selected: string[] | null
  has_work_history: boolean
  /** Why the scores are missing although there is a work history. */
  score_error: string | null
  /** The feed sync a save started (new categories are pulled right away). */
  sync_job_id?: string | null
}

export const jobCategoriesApi = {
  /** Can take a few seconds after the work history changed: the fit scores are computed then. */
  get: () => fetch(API).then((r) => parse<JobCategories>(r)),
  save: (selected: string[]) =>
    fetch(API, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ selected }),
    }).then((r) => parse<JobCategories>(r)),
}

/** `undefined` until loaded; shared by the Jobs page, its first-run picker and the add-job pill. */
export const jobCategoriesStore = createStore<JobCategories | undefined>(undefined)

let loading: Promise<JobCategories> | null = null

/** (Re)load the categories into the store; concurrent calls share one request. */
export function loadJobCategories(): Promise<JobCategories> {
  loading ??= jobCategoriesApi.get().then(
    (data) => {
      loading = null
      jobCategoriesStore.set(data)
      return data
    },
    (err) => {
      loading = null
      throw err
    },
  )
  return loading
}

export async function saveJobCategories(selected: string[]): Promise<JobCategories> {
  const data = await jobCategoriesApi.save(selected)
  jobCategoriesStore.set(data)
  return data
}

/** The line under the picker: what the % means, or why there is none. */
export function scoreHint(data: JobCategories): string {
  if (!data.has_work_history) return 'Add your work history to see how well each category fits you.'
  if (data.score_error) return 'Could not rate the categories against your work history right now.'
  return 'The % is how well each category fits your work history.'
}

/** Whether any category has a fit score (they are then sorted best first). */
export const scored = (data: JobCategories) => data.categories.some((c) => c.score !== null)
