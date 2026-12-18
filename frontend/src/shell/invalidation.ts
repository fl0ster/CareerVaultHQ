import type { QueryKey } from '@tanstack/react-query'
import { APPLICATIONS_CHANGED } from '../applications/api.ts'
import { JOBS_CHANGED } from '../jobs/api.ts'
import { QUEUE_JOB_FINISHED } from '../queue/api.ts'
import { WORK_HISTORY_CHANGED } from '../work-history/api.ts'
import { qk, queryClient } from './queryClient.ts'

/**
 * What each app-wide change makes out of date. Queries on screen refetch right away; the rest
 * are marked stale and refetch (showing the cached copy meanwhile) when next shown.
 */
const STALE_AFTER: Record<string, QueryKey[]> = {
  [APPLICATIONS_CHANGED]: [qk.applications.all, qk.dashboard, qk.navCounts, qk.companies.all],
  [JOBS_CHANGED]: [qk.jobs.all, qk.dashboard, qk.navCounts],
  [WORK_HISTORY_CHANGED]: [qk.workHistory, qk.journals, qk.navCounts, qk.companies.all],
  // The worker finished something: a scrape, scoring, the Gmail monitor.
  [QUEUE_JOB_FINISHED]: [qk.dashboard, qk.navCounts],
}

for (const [event, keys] of Object.entries(STALE_AFTER)) {
  window.addEventListener(event, () => {
    for (const queryKey of keys) void queryClient.invalidateQueries({ queryKey })
  })
}

// The Jobs page's rows kept from the last visit (JobsSession) cannot be refetched, only polled
// for new scores, which misses a decision made elsewhere: start over after one. While the page
// is open this does nothing, as it saves its rows when left.
for (const event of [APPLICATIONS_CHANGED, JOBS_CHANGED]) {
  window.addEventListener(event, () => queryClient.removeQueries({ queryKey: qk.jobs.session }))
}
