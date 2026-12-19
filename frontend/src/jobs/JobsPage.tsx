import { Search, Send } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import './jobs.css'
import '../applications/applications.css'
import {
  type EvaluatedJob,
  type EvaluatedJobDetail,
  type JobDecision,
  isRelevant,
  jobsApi,
  notifyJobsChanged,
} from './api.ts'
import { processingStore } from './processingStore.ts'
import JobView from './JobView.tsx'
import RelevanceMeter from './RelevanceMeter.tsx'
import JobLink from './JobLink.tsx'
import AddJobComposer from './AddJobComposer.tsx'
import SwipeDeck from './SwipeDeck.tsx'
import MatchingSettings from './MatchingSettings.tsx'
import CategorySetup from './CategorySetup.tsx'
import JobCategoriesDialog from './JobCategoriesDialog.tsx'
import { jobCategoriesStore, loadJobCategories } from './categories.ts'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import '../companies/tags.css'
import CompanyDialog from '../companies/CompanyDialog.tsx'
import { APPLICATIONS_CHANGED, applicationsApi, notifyApplicationsChanged, serverDate } from '../applications/api.ts'
import { describeError } from '../cv/api.ts'
import DayGroup from '../shell/DayGroup.tsx'
import { groupByDay } from '../shell/days.ts'
import type { Crumb } from '../shell/nav.ts'
import { useDetailScroll } from '../shell/useDetailScroll.ts'
import { useStore } from '../shell/store.ts'
import { RowChevron } from '../shell/OpenChevron.tsx'
import { openOnClick } from '../shell/openOnClick.ts'
import { useStuck } from '../shell/useStuck.ts'
import EmptyState from '../mascot/EmptyState.tsx'
import LoadingState from '../shell/LoadingState.tsx'
import ErrorState from '../mascot/ErrorState.tsx'
import { FeedNotice } from './FeedBar.tsx'
import { useFeed } from './feed.ts'
import { useStoredState } from '../shell/useStoredState.ts'
import { qk, queryClient } from '../shell/queryClient.ts'

const PAGE_SIZE = 50
/** Rows per request while polling for newly scored jobs (the API maximum). */
const POLL_PAGE_SIZE = 200
/** How often the tab checks for newly evaluated jobs, in ms. Only a fallback: a change in the
 * menu's inbox count, focus and visibility changes check right away. */
const POLL_INTERVAL = 120_000
const SEARCH_MIN_CHARS = 3
const SEARCH_DEBOUNCE_MS = 300
/** How often a manually added job's parse / evaluation is checked, in ms. */
const PROCESSING_POLL_MS = 2_500

/** Feed order: newest job first (stable across re-scores). */
const byIdDesc = (a: EvaluatedJob, b: EvaluatedJob) => b.id - a.id

/** How the inbox is shown: a list with buttons, or one card at a time to swipe. */
const INBOX_MODES = ['list', 'swipe'] as const

/** A decision made on this page, kept so it can be undone ("Back" in swipe mode). */
type Decided = { job: EvaluatedJob; decision: JobDecision; applicationId: number | null }

/** Section a re-scored job stays in until the next full reload, whatever its new score. */
type Section = 'inbox' | 'feed'

/** What the page had loaded when it was left: the rows and the paging and polling cursors.
 * Kept in the query cache so coming back shows them at once and only polls for what changed
 * meanwhile. Dropped when jobs or applications change elsewhere (shell/invalidation.ts): the
 * polls would not catch a decision made there on a row already loaded. */
export type JobsSession = {
  inbox: EvaluatedJob[]
  feed: EvaluatedJob[]
  hasMore: boolean
  profileId: number | null
  oldest: number | null
  scored: number
  pinned: Map<number, Section>
}

/** `jobs` with each score's `outdated` flag recomputed against the profiles built from the
 * current work history (`current`); the same array when nothing changed. */
function withOutdated(jobs: EvaluatedJob[], current: Set<number>): EvaluatedJob[] {
  const isStale = (j: EvaluatedJob) => !current.has(j.evaluation.candidate_profile_id)
  if (jobs.every((j) => isStale(j) === j.evaluation.outdated)) return jobs
  return jobs.map((j) => {
    const outdated = isStale(j)
    return outdated === j.evaluation.outdated ? j : { ...j, evaluation: { ...j.evaluation, outdated } }
  })
}

/** The inbox to show after a poll, newest job first, without moving what is on screen: the
 * jobs already shown keep their order (with fresh data from the server), whatever the server
 * now says. Newly arrived jobs go in newest first: at the top of the list, or, while swiping
 * (`keepTop`), right under the card being decided so the top card never changes. Jobs pinned
 * to the inbox stay even when the server no longer lists them; jobs pinned to the feed are
 * left out. */
function placeInbox(
  server: EvaluatedJob[],
  previous: EvaluatedJob[],
  pinned: Map<number, Section>,
  keepTop: boolean,
): EvaluatedJob[] {
  const byId = new Map(server.map((j) => [j.id, j]))
  const known = new Set(previous.map((j) => j.id))
  const kept = previous.flatMap((job) => {
    const pin = pinned.get(job.id)
    if (pin === 'feed') return []
    const fresh = byId.get(job.id)
    return fresh ? [fresh] : pin === 'inbox' ? [job] : []
  })
  const arrived = server.filter((j) => !known.has(j.id) && !pinned.has(j.id)).sort(byIdDesc)
  const at = keepTop && kept.length > 0 ? 1 : 0
  return [...kept.slice(0, at), ...arrived, ...kept.slice(at)]
}

function JobRow({
  job,
  inbox,
  busy,
  error,
  onSelect,
  onDecide,
  onRescored,
  onOpenCompany,
}: {
  job: EvaluatedJob
  /** Undecided relevant job: shows the accept / reject buttons. */
  inbox: boolean
  busy: boolean
  error: string | null
  onSelect: (job: EvaluatedJob) => void
  onDecide: (job: EvaluatedJob, decision: JobDecision) => void
  onRescored: (job: EvaluatedJobDetail) => void
  onOpenCompany: (companyId: string) => void
}) {
  const classes = ['job-item', 'clickable-row']
  if (!inbox && !isRelevant(job.evaluation)) classes.push('dimmed')
  if (!inbox && job.decision === 'rejected') classes.push('rejected')

  return (
    <li className={classes.join(' ')} onClick={openOnClick(() => onSelect(job))}>
      <div className="job-row-wrap">
        <button type="button" className="job-row" onClick={() => onSelect(job)}>
          <div className="job-main">
            <RelevanceMeter
              relevance={job.evaluation.relevance}
              outdated={job.evaluation.outdated}
              explanation={job.evaluation.explanation}
              growthReach={job.evaluation.growth_reach}
              workModeExcluded={job.evaluation.work_mode_excluded}
              locationExcluded={job.evaluation.location_excluded}
              workMode={job.work_mode}
              jobId={job.id}
              companyId={job.company_id}
              filteredOut={job.company_filtered_out}
              onRescored={onRescored}
            />
            <span className="job-title item-title">
              {job.title ?? job.link}
              <JobLink href={job.link} title={job.title} nested />
            </span>
            <div className="job-meta">
              {job.application_id != null && (
                <span>
                  <span
                    className="badge job-application-pill"
                    role="img"
                    title="Application created"
                    aria-label="Application created"
                  >
                    <Send size={12} aria-hidden="true" />
                  </span>
                </span>
              )}
              {job.company && (
                <span className="job-company">
                  {job.company_id != null ? (
                    <CompanyTagBadge
                      companyId={job.company_id}
                      tag={job.company_tag}
                      filteredOut={job.company_filtered_out}
                      name={job.company}
                      onOpenCompany={onOpenCompany}
                    />
                  ) : (
                    job.company
                  )}
                </span>
              )}
              <span>{job.source}</span>
            </div>
          </div>
        </button>
        {inbox && (
          <div className="job-side" data-no-open>
            <div className="job-decide">
              <button
                type="button"
                className="small decide accept"
                onClick={() => onDecide(job, 'accepted')}
                disabled={busy}
                title="Create an application for this job"
                aria-label={`Create an application for ${job.title ?? 'this job'}`}
              >
                ✓
              </button>
              <button
                type="button"
                className="small secondary decide reject"
                onClick={() => onDecide(job, 'rejected')}
                disabled={busy}
                title="Not interested"
                aria-label={`Dismiss ${job.title ?? 'this job'}`}
              >
                ✕
              </button>
            </div>
          </div>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      <RowChevron />
    </li>
  )
}

type Props = {
  /** Id of the job shown in place of the list (from the URL), or null for the list. */
  detailId: string | null
  /** The inbox size from the menu badge (null until known). It changing while the page is
   * open means jobs were scored or decided elsewhere, so the page checks right away. */
  inboxCount: number | null
  onOpen: (id: number) => void
  onBack: () => void
  /** Breadcrumb entries after "Jobs" while a detail is open. */
  onCrumbsChange: (crumbs: Crumb[]) => void
}

export default function JobsPage({ detailId, inboxCount, onOpen, onBack, onCrumbsChange }: Props) {
  // Picked up where the last visit left off, if nothing changed elsewhere since (see JobsSession).
  const [session] = useState(() => queryClient.getQueryData<JobsSession>(qk.jobs.session))
  const [inbox, setInbox] = useState<EvaluatedJob[]>(session?.inbox ?? [])
  const [feed, setFeed] = useState<EvaluatedJob[]>(session?.feed ?? [])
  const [profileId, setProfileId] = useState<number | null | undefined>(session?.profileId)
  const [hasMore, setHasMore] = useState(session?.hasMore ?? true)
  const [loading, setLoading] = useState(false)
  /** Loading the jobs (or the search results) failed. */
  const [error, setError] = useState<string | null>(null)
  const [undoError, setUndoError] = useState<string | null>(null)
  const [companyId, setCompanyId] = useState<string | null>(null)
  const [busy, setBusy] = useState<Set<number>>(new Set())
  const [rowErrors, setRowErrors] = useState<Map<number, string>>(new Map())
  const [searchInput, setSearchInput] = useState('')
  // The term actually sent to the API: debounced, and empty until it has enough characters.
  const [search, setSearch] = useState('')
  /** Search results (null while loading the first page); unused without a search term. */
  const [results, setResults] = useState<EvaluatedJob[] | null>(null)
  const [resultsHasMore, setResultsHasMore] = useState(false)
  const [resultsLoading, setResultsLoading] = useState(false)
  const sentinel = useRef<HTMLDivElement>(null)
  const [inboxMode, setInboxMode] = useStoredState('cv-jobs-inbox-mode', INBOX_MODES, 'list')
  /** Decisions made here, newest last. */
  const [history, setHistory] = useState<Decided[]>([])
  const [undoing, setUndoing] = useState(false)
  /** Swipe mode celebrated the last card: hide the section until new jobs arrive. */
  const [cleared, setCleared] = useState(false)

  // Mirrors of state for async callbacks so they never read stale values.
  const loadingRef = useRef(false)
  const hasMoreRef = useRef(session?.hasMore ?? true)
  const profileRef = useRef<number | null | undefined>(session?.profileId)
  /** Oldest job id the feed endpoint returned: the paging cursor (the feed is ordered by
   * job id, so rows never move). Rows moved into the feed locally do not move it. */
  const oldestRef = useRef<number | null>(session?.oldest ?? null)
  /** Newest evaluation id polled so far: the polling cursor. Separate from the paging one
   * because a job can be scored (or re-scored) long after newer jobs were added. `null`
   * until the first page is loaded. */
  const scoredRef = useRef<number | null>(session?.scored ?? null)
  const inboxRef = useRef<EvaluatedJob[]>(session?.inbox ?? [])
  /** Bumped on every local decision; a poll that started before one is discarded. */
  const mutationRef = useRef(0)
  const pollingRef = useRef(false)
  /** Jobs re-scored here, pinned to the section they were in so they do not move. */
  const pinnedRef = useRef(new Map<number, Section>(session?.pinned))
  /** Jobs being re-scored with new matching settings: hidden from the inbox until the reload
   * that follows brings their new scores. */
  const [rescoring, setRescoring] = useState<ReadonlySet<number> | null>(null)

  useEffect(() => {
    inboxRef.current = inbox
  }, [inbox])

  // Leaving the page keeps what it loaded for the next visit (only once the first load is in).
  const feedRef = useRef(feed)
  useEffect(() => {
    feedRef.current = feed
  }, [feed])
  useEffect(
    () => () => {
      const profile = profileRef.current
      const scored = scoredRef.current
      if (profile === undefined || scored === null) return
      queryClient.setQueryData<JobsSession>(qk.jobs.session, {
        inbox: inboxRef.current,
        feed: feedRef.current,
        hasMore: hasMoreRef.current,
        profileId: profile,
        oldest: oldestRef.current,
        scored,
        pinned: new Map(pinnedRef.current),
      })
    },
    [],
  )
  const inboxModeRef = useRef(inboxMode)
  useEffect(() => {
    inboxModeRef.current = inboxMode
  }, [inboxMode])

  const detailOpen = detailId != null
  const openId = detailId != null && /^\d+$/.test(detailId) ? Number(detailId) : null
  useDetailScroll(detailOpen)
  // The search bar sticks under the top bar; once stuck it gets the top bar's translucent look.
  const toolbarRef = useRef<HTMLDivElement>(null)
  const stuck = useStuck(toolbarRef, !detailOpen)

  const onDetailTitle = useCallback(
    (title: string | null) => onCrumbsChange([{ label: title ?? 'Not found' }]),
    [onCrumbsChange],
  )
  useEffect(() => {
    if (!detailOpen) onCrumbsChange([])
    else if (openId == null) onCrumbsChange([{ label: 'Not found' }])
  }, [detailOpen, openId, onCrumbsChange])

  /** Put a job into the loaded part of the feed (replacing an existing copy). A job older
   * than the loaded pages is left out: it arrives with the page it belongs to. */
  const putInFeed = useCallback((job: EvaluatedJob) => {
    setFeed((prev) => {
      const rest = prev.filter((j) => j.id !== job.id)
      const oldest = oldestRef.current
      if (hasMoreRef.current && oldest !== null && job.id < oldest) return rest
      return [...rest, job].sort(byIdDesc)
    })
  }, [])

  /** Merge rows into the feed, replacing existing copies in place (the order is by job id).
   * Rows older than the loaded pages are left out: they arrive with the page they belong
   * to, already up to date. */
  const mergeFeed = useCallback((items: EvaluatedJob[]) => {
    const oldest = oldestRef.current
    const fresh = items.filter(
      (j) =>
        // A job pinned to the inbox stays there even when the server now lists it in the feed.
        pinnedRef.current.get(j.id) !== 'inbox' && !(hasMoreRef.current && oldest !== null && j.id < oldest),
    )
    if (fresh.length === 0) return
    setFeed((prev) => {
      const incoming = new Map(fresh.map((j) => [j.id, j]))
      return [...prev.filter((j) => !incoming.has(j.id)), ...fresh].sort(byIdDesc)
    })
  }, [])

  const loadMore = useCallback(async () => {
    if (loadingRef.current || !hasMoreRef.current || profileRef.current === undefined) return
    loadingRef.current = true
    setLoading(true)
    setError(null)
    try {
      const page = await jobsApi.feed({ before: oldestRef.current ?? undefined, limit: PAGE_SIZE })
      // Only the first page sets the polling cursor. A later (older) page may hold a newer
      // score than some update to an already loaded row that has not been polled yet, and
      // advancing past it would lose that update; polling those rows again is harmless.
      if (scoredRef.current === null) {
        scoredRef.current = page.items.reduce((max, j) => Math.max(max, j.evaluation.id), 0)
      }
      if (page.items.length > 0) oldestRef.current = page.items[page.items.length - 1].id
      hasMoreRef.current = page.has_more
      setHasMore(page.has_more)
      mergeFeed(page.items)
    } catch (e) {
      setError(`Could not load jobs: ${describeError(e)}`)
    } finally {
      loadingRef.current = false
      setLoading(false)
    }
  }, [mergeFeed])

  const reset = useCallback(() => {
    oldestRef.current = null
    scoredRef.current = null
    hasMoreRef.current = true
    pinnedRef.current.clear()
    setHasMore(true)
    setFeed([])
    setInbox([])
  }, [])

  /** Fetch the inbox and any newer feed rows. Also used for the first load. */
  const poll = useCallback(async () => {
    if (pollingRef.current) return
    pollingRef.current = true
    const version = mutationRef.current
    try {
      const box = await jobsApi.inbox()
      if (box.candidate_profile_id !== profileRef.current) {
        // First load, or a new candidate profile re-scored everything: start over.
        const first = profileRef.current === undefined
        profileRef.current = box.candidate_profile_id
        setProfileId(box.candidate_profile_id)
        if (!first) reset()
      }
      if (version !== mutationRef.current) return

      // Jobs that left the inbox elsewhere (e.g. an application made on another device)
      // move into the feed with their fresh state; jobs that entered it leave the feed.
      // Jobs re-scored here stay in their section (see placeInbox).
      // Rows loaded earlier carry the `outdated` flag of when they were fetched; recompute it
      // so a work history edit shows on every row without reloading them.
      const current = new Set(box.current_profile_ids)
      const nextInbox = withOutdated(placeInbox(box.items, inboxRef.current, pinnedRef.current, inboxModeRef.current === 'swipe'), current)
      const stillThere = new Set(nextInbox.map((j) => j.id))
      setFeed((prev) =>
        withOutdated(prev.some((j) => stillThere.has(j.id)) ? prev.filter((j) => !stillThere.has(j.id)) : prev, current),
      )
      setResults((prev) => (prev ? withOutdated(prev, current) : prev))
      const left = inboxRef.current.filter((j) => !stillThere.has(j.id))
      inboxRef.current = nextInbox
      setInbox(nextInbox)
      for (const job of left) {
        jobsApi
          .get(job.id)
          .then((fresh) => {
            if (fresh.evaluation) putInFeed({ ...job, ...fresh, evaluation: fresh.evaluation })
          })
          .catch(() => {
            /* it shows up again on the next reload */
          })
      }

      if (scoredRef.current === null) {
        await loadMore()
      } else {
        // Every job scored or re-scored since the last poll, oldest score first, page by
        // page; each lands in its place by job id.
        for (;;) {
          const fresh = await jobsApi.feed({ scored_after: scoredRef.current, limit: POLL_PAGE_SIZE })
          if (fresh.items.length === 0) break
          mergeFeed(fresh.items)
          scoredRef.current = fresh.items[fresh.items.length - 1].evaluation.id
          if (!fresh.has_more) break
        }
      }
      setError(null)
    } catch (e) {
      setError(`Could not load jobs: ${describeError(e)}`)
    } finally {
      pollingRef.current = false
    }
  }, [loadMore, mergeFeed, putInFeed, reset])

  /** The newest jobs were re-scored in place (same evaluation ids, so `scored_after` polling
   * misses them): load everything again. */
  const reload = useCallback(() => {
    reset()
    setRescoring(null)
    void poll()
    notifyJobsChanged()
  }, [reset, poll])

  // The menu badge saw the inbox change (new jobs scored, a decision made elsewhere): check
  // right away instead of waiting for the next interval. The first value is not a change.
  const seenInboxCount = useRef(inboxCount)
  useEffect(() => {
    const prev = seenInboxCount.current
    seenInboxCount.current = inboxCount
    if (prev === null || prev === inboxCount) return
    const timer = window.setTimeout(poll, 0)
    return () => window.clearTimeout(timer)
  }, [inboxCount, poll])

  // The page mounts on entry: the first poll loads everything, or, picking up a session, the
  // inbox and whatever was scored since. Then check for newly
  // evaluated jobs periodically and whenever the window regains focus or applications
  // change elsewhere in the app.
  useEffect(() => {
    const first = window.setTimeout(poll, 0)
    const timer = window.setInterval(() => {
      if (!document.hidden) poll()
    }, POLL_INTERVAL)
    const onVisible = () => {
      if (!document.hidden) poll()
    }
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', onVisible)
    window.addEventListener(APPLICATIONS_CHANGED, onVisible)
    return () => {
      window.clearTimeout(first)
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', onVisible)
      window.removeEventListener(APPLICATIONS_CHANGED, onVisible)
    }
  }, [poll])

  useEffect(() => {
    const term = searchInput.trim()
    const next = term.length >= SEARCH_MIN_CHARS ? term : ''
    const timer = window.setTimeout(() => setSearch(next), next ? SEARCH_DEBOUNCE_MS : 0)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  const searchControllerRef = useRef<AbortController | null>(null)
  const resultsRef = useRef<EvaluatedJob[] | null>(null)
  const loadResults = useCallback(
    async (fresh: boolean) => {
      if (!search) return
      if (!fresh && (searchControllerRef.current || !resultsRef.current)) return
      searchControllerRef.current?.abort()
      const controller = new AbortController()
      searchControllerRef.current = controller
      const prev = fresh ? [] : (resultsRef.current ?? [])
      const before = prev.length > 0 ? prev[prev.length - 1].id : undefined
      setResultsLoading(true)
      try {
        const page = await jobsApi.feed({ q: search, before, limit: PAGE_SIZE }, controller.signal)
        resultsRef.current = [...prev, ...page.items]
        setResults(resultsRef.current)
        setResultsHasMore(page.has_more)
        setError(null)
      } catch (e) {
        if (!controller.signal.aborted) setError(`Could not search jobs: ${describeError(e)}`)
      } finally {
        if (searchControllerRef.current === controller) searchControllerRef.current = null
        if (!controller.signal.aborted || !searchControllerRef.current) setResultsLoading(false)
      }
    },
    [search],
  )

  // A new term clears the previous results right away; the effect below fetches the new ones.
  const [resultsFor, setResultsFor] = useState('')
  if (resultsFor !== search) {
    setResultsFor(search)
    setResults(null)
    setResultsHasMore(false)
  }
  useEffect(() => {
    resultsRef.current = null
    if (search) loadResults(true)
    return () => searchControllerRef.current?.abort()
  }, [search, loadResults])

  // Load the next page whenever the sentinel below the list scrolls into view.
  useEffect(() => {
    const el = sentinel.current
    if (!el) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return
        if (search) {
          if (resultsHasMore) loadResults(false)
        } else loadMore()
      },
      { rootMargin: '400px' },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [loadMore, loadResults, search, resultsHasMore])

  /** Move a decided job out of the inbox into the chronological feed. */
  const leaveInbox = useCallback(
    (job: EvaluatedJob) => {
      mutationRef.current += 1
      pinnedRef.current.delete(job.id)
      if (inboxRef.current.some((j) => j.id === job.id)) {
        inboxRef.current = inboxRef.current.filter((j) => j.id !== job.id)
        setInbox(inboxRef.current)
        notifyJobsChanged()
      }
      putInFeed(job)
      setResults((prev) => prev?.map((j) => (j.id === job.id ? job : j)) ?? prev)
    },
    [putInFeed],
  )

  const setRowBusy = (id: number, on: boolean) =>
    setBusy((prev) => {
      const next = new Set(prev)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })

  const setRowError = (id: number, message: string | null) =>
    setRowErrors((prev) => {
      const next = new Map(prev)
      if (message) next.set(id, message)
      else next.delete(id)
      return next
    })

  /** Accept (create an application) or reject an inbox job; resolves to whether it worked. */
  const decide = async (job: EvaluatedJob, decision: JobDecision): Promise<boolean> => {
    setRowBusy(job.id, true)
    setRowError(job.id, null)
    mutationRef.current += 1
    try {
      if (decision === 'accepted') {
        const created = await applicationsApi.create({ job_evaluation_id: job.evaluation.id })
        leaveInbox({ ...job, application_id: created.id, decision: 'accepted' })
        setHistory((prev) => [...prev, { job, decision, applicationId: created.id }])
        notifyApplicationsChanged()
      } else {
        await jobsApi.decide(job.id, 'rejected')
        leaveInbox({ ...job, decision: 'rejected' })
        setHistory((prev) => [...prev, { job, decision, applicationId: null }])
      }
      return true
    } catch (e) {
      setRowError(job.id, describeError(e))
      return false
    } finally {
      setRowBusy(job.id, false)
    }
  }

  /** Undo the newest decision made here: delete the application it created (if any), forget
   * the decision and put the job back on top of the inbox. */
  const undo = async () => {
    const last = history[history.length - 1]
    if (!last || undoing) return
    setUndoing(true)
    setUndoError(null)
    mutationRef.current += 1
    try {
      if (last.applicationId != null) {
        await applicationsApi.remove(last.applicationId)
        // The application is gone: if clearing the decision fails below, a retry must not try
        // to delete it again (that 404s and would never reach clearDecision).
        setHistory((prev) =>
          prev.map((entry) => (entry === last ? { ...entry, applicationId: null } : entry)),
        )
      }
      await jobsApi.clearDecision(last.job.id)
      setHistory((prev) => prev.slice(0, -1))
      const restored: EvaluatedJob = { ...last.job, decision: null, application_id: null }
      pinnedRef.current.delete(restored.id)
      inboxRef.current = [restored, ...inboxRef.current.filter((j) => j.id !== restored.id)]
      setInbox(inboxRef.current)
      setFeed((prev) => prev.filter((j) => j.id !== restored.id))
      setResults((prev) => prev?.map((j) => (j.id === restored.id ? restored : j)) ?? prev)
      notifyJobsChanged()
      // applicationsApi.remove already announced the deleted application.
    } catch (e) {
      setUndoError(`Could not undo: ${describeError(e)}`)
    } finally {
      setUndoing(false)
    }
  }

  /** An application was created from the job view ("Apply"). */
  const applicationCreated = (jobId: number, applicationId: number) => {
    const update = (j: EvaluatedJob): EvaluatedJob =>
      j.id === jobId ? { ...j, application_id: applicationId, decision: 'accepted' } : j
    const inInbox = inbox.find((j) => j.id === jobId)
    if (inInbox) leaveInbox(update(inInbox))
    else {
      setFeed((prev) => prev.map(update))
      setResults((prev) => prev?.map(update) ?? prev)
    }
  }

  /** A job was re-scored against the latest profile: show the new score in place. The job
   * keeps its position, even if the new score crosses the relevance threshold, until the
   * next full reload. */
  const rescored = useCallback((fresh: EvaluatedJobDetail) => {
    if (!fresh.evaluation) return
    const evaluation = fresh.evaluation
    const update = (j: EvaluatedJob): EvaluatedJob => (j.id === fresh.id ? { ...j, evaluation } : j)
    mutationRef.current += 1
    const inInbox = inboxRef.current.some((j) => j.id === fresh.id)
    pinnedRef.current.set(fresh.id, inInbox ? 'inbox' : 'feed')
    // Re-scoring may have generated a new profile; it is not a reason to reload the list.
    profileRef.current = evaluation.candidate_profile_id
    setProfileId(evaluation.candidate_profile_id)
    inboxRef.current = inboxRef.current.map(update)
    setInbox(inboxRef.current)
    setFeed((prev) => prev.map(update))
    setResults((prev) => prev?.map(update) ?? prev)
    // The new score may move the job in or out of the inbox: refresh the menu badge.
    notifyJobsChanged()
  }, [])

  // Manually added jobs still going through parse -> evaluate, newest first. Kept in a store
  // so they are still followed after leaving the page and coming back.
  const processing = useStore(processingStore)
  const setProcessing = processingStore.set
  const hasProcessing = processing.some((p) => !p.error)
  useEffect(() => {
    if (!hasProcessing) return
    const timer = window.setInterval(async () => {
      for (const item of processingStore.get()) {
        if (item.error) continue
        try {
          const status = await jobsApi.manualStatus(item.jobId)
          if (status.status === 'FAILED') {
            processingStore.set((prev) =>
              prev.map((p) => (p.jobId === item.jobId ? { ...p, error: status.error ?? 'Parsing failed' } : p)),
            )
          } else if (status.status === 'COMPLETED') {
            const job = await jobsApi.get(item.jobId)
            if (job.evaluation) {
              processingStore.set((prev) => prev.filter((p) => p.jobId !== item.jobId))
              notifyJobsChanged()
              poll()
            }
          }
        } catch {
          /* try again on the next tick */
        }
      }
    }, PROCESSING_POLL_MS)
    return () => window.clearInterval(timer)
  }, [hasProcessing, poll])

  // Feed status, shown only when something is wrong. Syncing is automatic (see useFeed).
  const feedState = useFeed()

  // Job categories: nothing is pulled from the job boards until at least one is opted in to.
  // Reloaded on every visit (the fit scores follow the work history).
  const categories = useStore(jobCategoriesStore)
  const [categoriesOpen, setCategoriesOpen] = useState(false)
  const [categoriesError, setCategoriesError] = useState<string | null>(null)
  const loadCategories = useCallback(
    () =>
      loadJobCategories().then(
        () => setCategoriesError(null),
        (e) => setCategoriesError(`Could not load the job categories: ${describeError(e)}`),
      ),
    [],
  )
  useEffect(() => {
    void loadCategories()
  }, [loadCategories])
  const needsCategories = categories?.selected === null
  const skippedCategories = categories?.selected?.length === 0
  // From the work history itself: the candidate profile is only built once jobs are scored, so a
  // missing profile does not mean a missing history.
  const noWorkHistory = categories?.has_work_history === false

  const searching = search !== ''
  // The first-run category cloud: until a choice is made it is all the page shows (no search,
  // matching settings, feed notices, jobs or add-a-job button).
  const choosingCategories = categories != null && needsCategories
  const shownInbox = rescoring ? inbox.filter((j) => !rescoring.has(j.id)) : inbox
  const inboxIds = new Set(inbox.map((j) => j.id))
  const ordered = searching ? (results ?? []) : [...shownInbox, ...feed]
  const orderedIds = new Set(ordered.map((j) => j.id))
  // Shown in place at the top of the list until the scored row arrives from the API.
  const shownProcessing = searching ? [] : processing.filter((p) => !orderedIds.has(p.jobId))

  // The first load: until the jobs to decide and the first page of the feed are both in (also
  // after a full reload outside a search), only the waiting magpie shows: no search, settings,
  // notices or list.
  const firstLoad =
    !error && !choosingCategories && !searching && (profileId === undefined || (loading && feed.length === 0 && hasMore))

  const empty =
    profileId !== undefined && inbox.length === 0 && feed.length === 0 && !hasMore && shownProcessing.length === 0

  // New jobs to decide bring the section back after a celebrated empty deck.
  if (cleared && shownInbox.length > 0) setCleared(false)
  // The inbox gets its own section; after the last swipe it stays until Pica's celebration ends.
  const showInbox =
    !searching && (shownInbox.length > 0 || (inboxMode === 'swipe' && history.length > 0 && !cleared))
  const renderRow = (job: EvaluatedJob, inInbox: boolean) => (
    <JobRow
      key={job.id}
      job={job}
      inbox={inInbox}
      busy={busy.has(job.id)}
      error={rowErrors.get(job.id) ?? null}
      onSelect={(j) => onOpen(j.id)}
      onDecide={decide}
      onRescored={rescored}
      onOpenCompany={setCompanyId}
    />
  )
  /** Jobs under the day they were found. With `more` to load, the last day may be incomplete:
   * it has no count yet. */
  const renderByDay = (jobs: EvaluatedJob[], inInbox: (job: EvaluatedJob) => boolean, more: boolean) =>
    groupByDay(jobs, (j) => serverDate(j.found_at)).map(({ day, items }, i, days) => (
      <DayGroup
        key={day.getTime()}
        day={day}
        verb="Found"
        count={more && i === days.length - 1 ? null : items.length}
      >
        <ul className="job-list">{items.map((job) => renderRow(job, inInbox(job)))}</ul>
      </DayGroup>
    ))

  return (
    <>
      {detailOpen &&
        (openId != null ? (
          <JobView
            key={openId}
            jobId={openId}
            initial={[...inbox, ...feed, ...(results ?? [])].find((j) => j.id === openId) ?? null}
            onBack={onBack}
            onOpenCompany={setCompanyId}
            onApplicationCreated={(applicationId) => applicationCreated(openId, applicationId)}
            onRescored={rescored}
            onTitle={onDetailTitle}
          />
        ) : (
          <div className="detail-view detail-status">
            <ErrorState errors="Could not load the job: not found">
              <button type="button" className="secondary small" onClick={onBack}>
                Back to jobs
              </button>
            </ErrorState>
          </div>
        ))}

      {/* The list stays mounted under an open job so loaded pages and polling survive. */}
      <div hidden={detailOpen}>
        {firstLoad && <LoadingState />}

        <div ref={toolbarRef} className={stuck ? 'app-toolbar stuck' : 'app-toolbar'} hidden={choosingCategories || firstLoad}>
        <div className="jobs-controls">
          <span className="app-search app-search-box">
            <Search size={16} aria-hidden="true" className="app-search-icon" />
            <input
              type="search"
              aria-label="Search jobs by company or title"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </span>
          <MatchingSettings onRescoreStart={(ids) => setRescoring(new Set(ids))} onRescored={reload} />
        </div>
        </div>

        {!choosingCategories && !firstLoad && <FeedNotice problems={feedState.problems} feed={feedState.feed} />}

        {/* The jobs and the categories load apart; whatever failed shares one error state. */}
        <ErrorState
          errors={[error, categoriesError]}
          variant={ordered.length > 0 ? 'inline' : 'page'}
          onRetry={() => {
            if (error) void (searching ? loadResults(true) : poll())
            if (categoriesError) void loadCategories()
          }}
        />
        {undoError && <p className="error">{undoError}</p>}

        {choosingCategories && <CategorySetup data={categories} />}

        {choosingCategories || firstLoad ? null : searching && results !== null && results.length === 0 ? (
          <EmptyState variant="inline">No jobs match your search.</EmptyState>
        ) : !searching && empty && (needsCategories || error || categoriesError) ? null : !searching && empty ? (
          <EmptyState>
            {noWorkHistory ? (
              'Add your work history first; a candidate profile is built from it and scraped jobs are scored against it.'
            ) : skippedCategories ? (
              <>
                No job categories are selected, so no jobs are pulled from the job boards.{' '}
                <button type="button" className="secondary small cat-empty-action" onClick={() => setCategoriesOpen(true)}>
                  Choose job categories
                </button>
              </>
            ) : (
              'No evaluated jobs yet. New jobs appear here automatically once they are scraped and scored.'
            )}
          </EmptyState>
        ) : (
          <>
            {showInbox && (
              <section className="job-inbox" aria-labelledby="job-inbox-heading">
                <div className="job-inbox-head">
                  <h2 id="job-inbox-heading" className="job-inbox-title">
                    To decide <span className="job-inbox-count">{shownInbox.length}</span>
                  </h2>
                  <div className="segmented" role="group" aria-label="Show jobs to decide as">
                    {INBOX_MODES.map((m) => (
                      <button
                        key={m}
                        type="button"
                        className={inboxMode === m ? 'tab active' : 'tab'}
                        aria-pressed={inboxMode === m}
                        onClick={() => setInboxMode(m)}
                      >
                        {m === 'list' ? 'List' : 'Swipe'}
                      </button>
                    ))}
                  </div>
                </div>
                {inboxMode === 'swipe' ? (
                  <SwipeDeck
                    jobs={shownInbox}
                    busy={busy}
                    errors={rowErrors}
                    canUndo={history.length > 0}
                    undoing={undoing}
                    active={!detailOpen}
                    onDecide={decide}
                    onUndo={undo}
                    onSelect={(j) => onOpen(j.id)}
                    onRescored={rescored}
                    onOpenCompany={setCompanyId}
                    onCleared={() => setCleared(true)}
                  />
                ) : (
                  <ul className="job-list">{shownInbox.map((job) => renderRow(job, true))}</ul>
                )}
              </section>
            )}
            <ul className="job-list">
              {shownProcessing.map((p) => (
                <li
                  key={`processing-${p.jobId}`}
                  className={p.error ? 'job-item processing failed' : 'job-item processing'}
                  aria-busy={!p.error}
                >
                  <div className="job-row-wrap">
                    <div className="job-row">
                      <div className="job-main">
                        <span className="job-title">{p.title}</span>
                        <div className="job-meta">
                          {p.company && <span className="job-company">{p.company}</span>}
                          <span>manual</span>
                          <span>{p.error ? 'could not be processed' : 'processing…'}</span>
                        </div>
                      </div>
                    </div>
                    <div className="job-side">
                      {p.error ? (
                        <button
                          type="button"
                          className="small secondary"
                          onClick={() => setProcessing((prev) => prev.filter((x) => x.jobId !== p.jobId))}
                        >
                          Dismiss
                        </button>
                      ) : (
                        <span className="relevance pending" title="Being parsed and scored" />
                      )}
                    </div>
                  </div>
                  {p.error && <p className="error">{p.error}</p>}
                </li>
              ))}
            </ul>
            {renderByDay(
              searching ? ordered : feed,
              (job) => searching && inboxIds.has(job.id),
              searching ? resultsHasMore : hasMore,
            )}
          </>
        )}

        <div ref={sentinel} className="sentinel">
          {(searching ? resultsLoading : loading) && !choosingCategories && !firstLoad && <span className="spinner" aria-hidden="true" />}
          {!searching && !choosingCategories && !hasMore && feed.length > 0 && (
            <EmptyState variant="inline">All jobs loaded.</EmptyState>
          )}
        </div>
      </div>

      {/* Only once everything is in: not over the loading skeleton, nor before the categories decide
          whether the first-run picker takes over the page. */}
      {!detailOpen && !choosingCategories && !firstLoad && (categories != null || categoriesError !== null) && (
        <AddJobComposer
          onAdded={(status, input) =>
            setProcessing((prev) => [
              { jobId: status.job_id, title: input.title.trim(), company: input.company.trim(), error: null },
              ...prev,
            ])
          }
          onCategories={() => setCategoriesOpen(true)}
          categoryCount={categories?.selected?.length ?? null}
        />
      )}

      {categoriesOpen && <JobCategoriesDialog onClose={() => setCategoriesOpen(false)} />}

      {companyId != null && (
        <CompanyDialog key={companyId} companyId={companyId} onClose={() => setCompanyId(null)} />
      )}
    </>
  )
}
