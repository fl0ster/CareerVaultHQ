import { queryOptions, useQuery } from '@tanstack/react-query'
import { qk, queryClient } from '../shell/queryClient.ts'
import { type CandidateDetails, candidateDetailsApi } from './api.ts'

/**
 * The saved candidate details, shared through the query cache by the side menu's profile card,
 * the personal details form and the matching settings, so a save shows up everywhere straight
 * away. `null` when nothing was saved yet.
 */
const candidateDetailsQuery = queryOptions({
  queryKey: qk.candidateDetails,
  queryFn: ({ signal }) => candidateDetailsApi.get(signal),
  // Loaded once (they only change through this app, which updates the cache when it saves
  // them): the picture can be large, and the menu card shows them all the time.
  staleTime: Infinity,
})

/** The details (`undefined` until loaded). `fresh` reloads them on mount (the details form). */
export const useCandidateDetails = (fresh = false) =>
  useQuery({ ...candidateDetailsQuery, refetchOnMount: fresh ? 'always' : true })

/** The details as cached, loading them first if they never were. */
export const loadCandidateDetails = (): Promise<CandidateDetails | null> =>
  queryClient.ensureQueryData(candidateDetailsQuery)

/** The cached details; `undefined` while not loaded. */
export const getCandidateDetails = () => queryClient.getQueryData(candidateDetailsQuery.queryKey)

/** Shares freshly saved details with everything showing them. */
export const setCandidateDetails = (details: CandidateDetails | null) =>
  queryClient.setQueryData(candidateDetailsQuery.queryKey, details)

/** Fields that must be filled for the profile to count as set up (the starred form fields). */
export const REQUIRED_FIELDS = ['first_name', 'last_name'] as const satisfies readonly (keyof CandidateDetails)[]

export type RequiredValues = Pick<CandidateDetails, (typeof REQUIRED_FIELDS)[number]>

export const isProfileComplete = (d: RequiredValues | null | undefined) =>
  !!d && REQUIRED_FIELDS.every((f) => d[f].trim() !== '')
