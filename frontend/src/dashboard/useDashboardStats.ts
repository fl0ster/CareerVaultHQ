import { useQuery } from '@tanstack/react-query'
import { qk } from '../shell/queryClient.ts'
import { type DashboardStats, dashboardApi } from './api.ts'

/** Fallback for changes nothing announces (e.g. another device), in ms. */
const POLL_INTERVAL = 60_000

type StatsState = { stats: DashboardStats | null; error: string | null }

/**
 * The dashboard numbers: the last ones shown straight away, reloaded on every visit, when
 * jobs or applications change here or the worker finishes a job (see shell/invalidation.ts),
 * when the window regains focus, and otherwise every minute while the tab is visible. `retry`
 * loads them again after an error.
 */
export function useDashboardStats(): StatsState & { retry: () => void } {
  const query = useQuery({
    queryKey: qk.dashboard,
    queryFn: ({ signal }) => dashboardApi.stats(signal),
    refetchInterval: POLL_INTERVAL,
  })
  const stats = query.data ?? null
  // Keep the last numbers on screen; only report the error when there are none (and not
  // while trying again: the loading bird shows then).
  const error = stats || !query.error || query.isFetching ? null : query.error.message
  return { stats, error, retry: () => void query.refetch() }
}
