import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { type NavCounts, navApi } from './api.ts'
import { qk } from './queryClient.ts'

/** Fallback for changes nothing announces (e.g. another device), in ms. */
const POLL_INTERVAL = 15_000

/**
 * The menu badge counts. Only the page on screen is mounted, so the shell keeps these up
 * to date by itself: right away when something here changes jobs, applications or the work
 * history or the worker finishes a job (see shell/invalidation.ts), when the window comes back
 * into view, when `refreshKey` changes (pass the current page), and otherwise every few seconds
 * while the tab is visible.
 *
 * Null until a request succeeds; a failed request keeps the last counts. The object stays the
 * same while nothing changed (structural sharing), so dependants do not re-run.
 */
export function useNavCounts(refreshKey: unknown): NavCounts | null {
  const { data, refetch } = useQuery({
    queryKey: qk.navCounts,
    queryFn: ({ signal }) => navApi.counts(signal),
    refetchInterval: POLL_INTERVAL,
  })

  // Joins the request already running (the first load) instead of starting another.
  useEffect(() => {
    void refetch({ cancelRefetch: false })
  }, [refreshKey, refetch])

  return data ?? null
}
