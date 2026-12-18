import { queryOptions, useQuery } from '@tanstack/react-query'
import { qk, queryClient } from '../shell/queryClient.ts'

/** Outcome buckets and the positions held at the company (``CAREER``), in display order; see
 * ``GET /api/companies/application-stats``. */
export const OUTCOMES = [
  { key: 'APPLIED', label: 'Applied', icon: '✉' },
  { key: 'INTERVIEW', label: 'Interview', icon: '💬' },
  // Tinted to a muted ghost colour (see tags.css).
  { key: 'GHOSTED', label: 'Ghosted', icon: '👻' },
  { key: 'REJECTED', label: 'Rejected', icon: '✕' },
  { key: 'OFFER', label: 'Offer', icon: '🏆' },
  // Shown as a greyed, struck-through trophy (see tags.css).
  { key: 'DECLINED', label: 'Declined offer', icon: '🏆' },
  { key: 'CAREER', label: 'Positions in your career', icon: '💼' },
] as const

export type CompanyStats = Partial<Record<(typeof OUTCOMES)[number]['key'], number>>

const statsQuery = queryOptions({
  queryKey: qk.companies.applicationStats,
  queryFn: ({ signal }): Promise<Record<string, CompanyStats>> =>
    fetch('/api/companies/application-stats', { signal }).then((r) =>
      r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)),
    ),
  // Loaded once, then only reloaded after a change to the applications or the career
  // (shell/invalidation.ts). A failed load keeps the previous stats: they are a hint only.
  staleTime: Infinity,
})

/** Reloads the stats (called after an application is created, changed or deleted). */
export function refreshCompanyApplicationStats() {
  void queryClient.invalidateQueries({ queryKey: qk.companies.applicationStats })
}

/** Applications to the company counted by outcome (empty without any). */
export function useCompanyApplicationStats(companyId: string | null | undefined): CompanyStats {
  const { data } = useQuery(statsQuery)
  return (companyId != null && data?.[companyId]) || {}
}
