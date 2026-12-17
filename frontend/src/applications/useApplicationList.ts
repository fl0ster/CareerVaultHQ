import { type Dispatch, type SetStateAction, useEffect, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { describeError, isInProgress, isTailoring } from '../cv/api.ts'
import {
  type Application,
  type ApplicationPage,
  type ApplicationStatus,
  ACCEPTED_STATUS,
  DECLINED_STATUS,
  OFFER_STATUS,
  applicationsApi,
  notifyApplicationsChanged,
} from './api.ts'
import type { EvaluatedJobDetail } from '../jobs/api.ts'
import type { Crumb } from '../shell/nav.ts'
import { qk, queryClient } from '../shell/queryClient.ts'
import { useDetailScroll } from '../shell/useDetailScroll.ts'

const PAGE_SIZE = 200
const CV_POLL_MS = 3000
const SEARCH_MIN_CHARS = 3
const SEARCH_DEBOUNCE_MS = 300

export type ApplicationListOptions = {
  /** Status key the list is limited to, or undefined for every status. */
  status: string | undefined
  /** Id of the application shown in place of the list (from the URL), or null for the list. */
  detailId: string | null
  /** Leaves the open application (used by the pages' back button, not by the hook). */
  onBack: () => void
  /** Breadcrumb entries after the page name while a detail is open. */
  onCrumbsChange: (crumbs: Crumb[]) => void
}

export type ApplicationList = {
  applications: Application[] | null
  setApplications: Dispatch<SetStateAction<Application[] | null>>
  statuses: ApplicationStatus[]
  /** What failed to load (the statuses, the list), for one error state. */
  loadErrors: string[]
  /** Loads the list, the open application and, after a failure, the statuses again. */
  retry: () => void
  /** A change made from the list failed (status, offer answer). */
  error: string | null
  setError: (error: string | null) => void
  searchInput: string
  setSearchInput: (value: string) => void
  /** The term actually sent to the API: debounced, and empty until it has enough characters. */
  search: string
  detailOpen: boolean
  openId: number | null
  selected: Application | null
  detailError: string | null
  /** Bumped when an application reaches the offer stage from this page; replays the confetti. */
  celebrations: number
  /** How many listed applications have each status key. */
  counts: Map<string, number>
  /** An application changed on this page. */
  replace: (updated: Application) => void
  /** An offer was accepted from the open application, which stays on screen. */
  acceptedInView: (updated: Application) => void
  /** The application's job was re-scored from its relevance meter. */
  rescored: (fresh: EvaluatedJobDetail) => void
}

/** Something the worker is still doing for the application: keep polling it. */
const workPending = (a: Application) =>
  (a.cv != null && isInProgress(a.cv)) ||
  a.career_growth?.status === 'queued' ||
  [...a.events, ...a.planned_events].some((e) => e.prep_sheet?.status === 'queued')

/** Applies a change to an application to every cached copy of it (each list, its detail). */
function updateCached(id: number, update: (a: Application) => Application) {
  queryClient.setQueriesData<ApplicationPage>({ queryKey: qk.applications.lists }, (page) =>
    page && page.items.some((a) => a.id === id) ? { ...page, items: page.items.map((a) => (a.id === id ? update(a) : a)) } : page,
  )
  queryClient.setQueryData<Application>(qk.applications.detail(id), (prev) => (prev ? update(prev) : prev))
}

/** Loading, refreshing and updating a list of applications plus the one open in place of it.
 * Shared by the Applications, Interviews and Offers pages. Everything comes from the query
 * cache, so a page shows what it listed last time straight away and refreshes it in the
 * background; changes made anywhere in the app refetch it (shell/invalidation.ts). */
export function useApplicationList({ status, detailId, onCrumbsChange }: ApplicationListOptions): ApplicationList {
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const openId = detailId != null && /^\d+$/.test(detailId) ? Number(detailId) : null
  const detailOpen = detailId != null
  useDetailScroll(detailOpen)

  const statusesQuery = useQuery({
    queryKey: qk.applications.statuses,
    queryFn: ({ signal }) => applicationsApi.statuses(signal),
    staleTime: Infinity,
  })
  const statuses = statusesQuery.data ?? []

  useEffect(() => {
    const term = searchInput.trim()
    const next = term.length >= SEARCH_MIN_CHARS ? term : ''
    const timer = window.setTimeout(() => setSearch(next), next ? SEARCH_DEBOUNCE_MS : 0)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  const listKey = qk.applications.list({ status, q: search || undefined })
  const listQuery = useQuery({
    queryKey: listKey,
    queryFn: ({ signal }) => applicationsApi.list({ limit: PAGE_SIZE, status, q: search || undefined }, signal),
    // A new search term keeps the previous results on screen until its own arrive.
    placeholderData: keepPreviousData,
    // Keep polling while a CV is being generated or an offer assessed by the worker.
    refetchInterval: (query) => (query.state.data?.items.some(workPending) ? CV_POLL_MS : false),
  })
  const applications = listQuery.data?.items ?? null
  const setApplications: Dispatch<SetStateAction<Application[] | null>> = (next) =>
    queryClient.setQueryData<ApplicationPage>(listKey, (page) => {
      if (!page) return page
      const items = typeof next === 'function' ? next(page.items) : next
      return items ? { ...page, items } : page
    })

  // The open application. Fetched by id so the view stays put even when the application is not
  // in the current list (filter, search, a deep link); the list's copy shows meanwhile.
  const detailQuery = useQuery({
    queryKey: qk.applications.detail(openId ?? -1),
    queryFn: ({ signal }) => applicationsApi.get(openId!, signal),
    enabled: openId != null,
    placeholderData: applications?.find((a) => a.id === openId),
    // Keep polling while its CV is being generated or a moved role tailored for one.
    refetchInterval: (query) => {
      const a = query.state.data
      return a && ((a.cv != null && isInProgress(a.cv)) || isTailoring(a.cv_overrides)) ? CV_POLL_MS : false
    },
  })
  const selected = openId == null ? null : (detailQuery.data ?? null)
  const detailError = openId != null && detailQuery.error ? describeError(detailQuery.error) : null

  // A change made from the list failed; cleared once the list is loaded again, as it then
  // shows what is actually saved.
  const [failure, setFailure] = useState<{ message: string; at: number } | null>(null)
  const error = failure && failure.at === listQuery.dataUpdatedAt ? failure.message : null
  const setError = (message: string | null) =>
    setFailure(message === null ? null : { message, at: listQuery.dataUpdatedAt })

  const retry = () => {
    if (statusesQuery.isError) void statusesQuery.refetch()
    void listQuery.refetch()
    if (openId != null) void detailQuery.refetch()
  }

  const loadErrors = [
    statusesQuery.error && `Could not load statuses: ${describeError(statusesQuery.error)}`,
    listQuery.error && `Could not load applications: ${describeError(listQuery.error)}`,
  ].filter((e): e is string => !!e)

  const rescored = (fresh: EvaluatedJobDetail) => {
    const score = fresh.evaluation
    if (!score) return
    for (const a of [...(applications ?? []), ...(selected ? [selected] : [])]) {
      if (a.job.id !== fresh.id) continue
      updateCached(a.id, (prev) => ({
        ...prev,
        evaluation: {
          id: score.id,
          candidate_profile_id: score.candidate_profile_id,
          relevance: score.relevance,
          outdated: score.outdated,
          explanation: score.explanation,
          growth_reach: score.growth_reach,
          work_mode_excluded: score.work_mode_excluded,
          location_excluded: score.location_excluded,
        },
      }))
    }
  }

  const title = selected ? (selected.job.title ?? 'Untitled job') : null
  const placeholder = detailOpen && !selected ? (detailError || openId == null ? 'Not found' : 'Loading…') : null
  useEffect(() => {
    const crumbs: Crumb[] = []
    if (title !== null) crumbs.push({ label: title })
    else if (placeholder) crumbs.push({ label: placeholder })
    onCrumbsChange(crumbs)
  }, [title, placeholder, onCrumbsChange])

  const [celebrations, setCelebrations] = useState(0)

  const replace = (updated: Application) => {
    const before = selected?.id === updated.id ? selected : applications?.find((a) => a.id === updated.id)
    // Only moving forward into the offer stage celebrates; undoing a decline/accept
    // (back to OFFER) does not.
    const prior = before?.status?.key
    if (updated.status?.key === OFFER_STATUS && prior !== OFFER_STATUS && prior !== DECLINED_STATUS && prior !== ACCEPTED_STATUS) {
      setCelebrations((n) => n + 1)
    }
    // A refetch started before this change may have read the application before it was saved:
    // cancel it (its rollback lands asynchronously, hence the wait) before storing the new copy.
    void queryClient.cancelQueries({ queryKey: qk.applications.all }).then(() => {
      updateCached(updated.id, () => updated)
      // The current status may have changed, which moves the application between the
      // Interviews / Offers pages and their menu counts; this refetches them.
      notifyApplicationsChanged()
    })
  }

  const acceptedInView = (updated: Application) => {
    setCelebrations((n) => n + 1)
    replace(updated)
  }

  const counts = new Map<string, number>()
  for (const a of applications ?? []) {
    const key = a.status?.key ?? ''
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }

  return {
    applications,
    setApplications,
    statuses,
    loadErrors,
    retry,
    error,
    setError,
    searchInput,
    setSearchInput,
    search,
    detailOpen,
    openId,
    selected,
    detailError,
    celebrations,
    counts,
    replace,
    acceptedInView,
    rescored,
  }
}

/** Props App gives each application list page (Applications, Interviews, Offers). */
export type ApplicationPageProps = Omit<ApplicationListOptions, 'status'> & {
  onOpen: (id: number) => void
}
