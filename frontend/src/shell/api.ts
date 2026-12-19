/** A bookmarked application, linked to from the menu. */
export type ApplicationBookmark = {
  application_id: number
  job_title: string | null
  company: string | null
}

/** A bookmarked interview round, linked to from the menu. */
export type InterviewBookmark = {
  application_id: number
  event_id: number
  /** Its place among the application's rounds, from 1. */
  number: number
  /** The kind of round; may be empty. */
  title: string
  job_title: string | null
  company: string | null
}

/** The numbers behind the menu badges, from one cheap request. */
export type NavCounts = {
  /** Undecided relevant jobs (the Jobs inbox). */
  jobs_inbox: number
  applications: number
  /** Applications shortlisted but not applied to yet. */
  shortlisted: number
  /** Applications currently in the interview stage. */
  interviews: number
  /** Applications currently with an offer. */
  offers: number
  /** Entries in the work history (My Career). */
  work_history: number
  /** Positions held now (started, no end date). */
  employment: number
  /** Positions held now without a work-journal note for a week. */
  journal_overdue: number
  application_bookmarks: ApplicationBookmark[]
  interview_bookmarks: InterviewBookmark[]
}

export const navApi = {
  counts: async (signal?: AbortSignal): Promise<NavCounts> => {
    const res = await fetch('/api/nav/counts', { signal })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return (await res.json()) as NavCounts
  },
}
