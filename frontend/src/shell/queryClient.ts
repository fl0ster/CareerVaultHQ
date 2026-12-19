import { QueryClient } from '@tanstack/react-query'

/**
 * The app's data cache. Only the page on screen is mounted, so without it every page entry
 * started from nothing; now a page shows what it loaded last time straight away and refreshes
 * it in the background (stale-while-revalidate).
 *
 * In memory only: nothing is written to storage, and signing out reloads the page, which
 * empties it.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Always stale: every page entry (and every change announced in invalidation.ts)
      // refetches, as before; the cached copy is only shown while that runs.
      staleTime: 0,
      // Keep a page's data for a while after leaving it, so going back is instant.
      gcTime: 30 * 60_000,
      // Fail at once, as before: every page has its own "Try again".
      retry: false,
      refetchOnWindowFocus: true,
    },
  },
})

/** Query keys, rooted by domain so a whole domain can be invalidated by its prefix. */
export const qk = {
  applications: {
    all: ['applications'] as const,
    /** Outside the `applications` root: they never change with the applications. */
    statuses: ['application-statuses'] as const,
    lists: ['applications', 'list'] as const,
    list: (filter: { status?: string; q?: string }) => ['applications', 'list', filter] as const,
    detail: (id: number) => ['applications', 'detail', id] as const,
  },
  jobs: {
    all: ['jobs'] as const,
    detail: (id: number) => ['jobs', 'detail', id] as const,
    /** Outside the `jobs` root: it depends on the posting's site, not on the job. */
    embeddable: (id: number) => ['job-embeddable', id] as const,
    /** The Jobs page's loaded rows and paging cursors (see JobsPage). */
    session: ['jobs', 'session'] as const,
  },
  workHistory: ['work-history'] as const,
  journals: ['journal'] as const,
  journal: (roleId: number) => ['journal', roleId] as const,
  dashboard: ['dashboard'] as const,
  navCounts: ['nav-counts'] as const,
  /** The bundled list behind the location picker. */
  cities: ['cities'] as const,
  candidateDetails: ['candidate-details'] as const,
  cvSettings: ['cv-settings'] as const,
  gmail: {
    all: ['gmail'] as const,
    settings: ['gmail', 'settings'] as const,
    mails: ['gmail', 'mails'] as const,
  },
  cost: (query: object) => ['cost', query] as const,
  companies: {
    all: ['companies'] as const,
    detail: (id: string) => ['companies', 'detail', id] as const,
    suggestions: (text: string) => ['companies', 'suggestions', text] as const,
    applicationStats: ['companies', 'application-stats'] as const,
  },
  /** A job's CVs; refetched whenever its latest CV changes. */
  cvs: (jobId: number, latestId: number | null) => ['cv', 'list', jobId, latestId] as const,
}
