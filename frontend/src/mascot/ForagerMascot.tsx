import { useEffect, useRef, useState } from 'react'
import Magpie, { type Mood } from './Magpie.tsx'
import JobRow from './JobRow.tsx'
import { plural, useCelebration } from './jobs.ts'
import { useQueueStatus } from '../queue/useQueueStatus.ts'
import type { QueueJob } from '../queue/api.ts'
import { useActivity } from '../activity/useActivity.ts'
import type { ActivitySummary } from '../activity/api.ts'
import type { Allowance } from '../cost/api.ts'
import { formatUsd } from '../cost/format.ts'
import { pageHref } from '../shell/nav.ts'
import UsageMeter from '../shell/UsageMeter.tsx'

/** What the magpie is doing for the user, by the task's function name. */
const LABELS: Record<string, string> = {
  ingest_postings: 'Looking for new jobs',
  parse_job: 'Reading a job ad',
  enrich_job: 'Reading a job ad',
  evaluate_pending_jobs: 'Scoring new jobs',
  evaluate_parse_results: 'Scoring a job',
  rescore_parse_results: 'Rescoring a job',
  rescore_recent_jobs: 'Rescoring your jobs',
  generate_cv: 'Writing your CV',
  tailor_moved_role: 'Writing your CV',
  compile_latex: 'Building your PDF',
  import_cv: 'Reading your CV',
  prefill_work_entry: 'Filling in your career',
  refresh_work_journal: 'Summarising your journal',
  assess_career_growth: 'Weighing an offer',
  check_rejection_mails: 'Checking your Gmail',
  cleanup_old_jobs: 'Tidying up',
}

const label = (job: QueueJob) => LABELS[job.kind] ?? 'Working for you'

const matches = (n: number) => `${n} strong ${n === 1 ? 'match' : 'matches'}`

function dayOf(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long', timeZone: 'UTC' })
}

function nextCheck(summary: ActivitySummary, now: number): string {
  if (!summary.next_check_at) return 'Looking again in a moment'
  const minutes = Math.max(1, Math.ceil((new Date(summary.next_check_at).getTime() - now) / 60_000))
  return `Next check in ${minutes} min`
}

function AllowanceMeter({ allowance }: { allowance: Allowance }) {
  if (allowance.limit === null) return <p className="queue-empty">Unlimited this month.</p>
  return (
    <UsageMeter
      label={`Renews on ${dayOf(allowance.resets_at)}`}
      value={allowance.used}
      max={allowance.limit}
      text={`${formatUsd(allowance.used)} of ${formatUsd(allowance.limit)}`}
      full={allowance.blocked !== null}
    />
  )
}

function Today({ summary, now }: { summary: ActivitySummary; now: number }) {
  const cap = summary.daily_cap
  return (
    <div className="forager-today">
      {cap !== null ? (
        <UsageMeter
          label="Jobs scored"
          value={summary.scored_today}
          max={cap}
          text={`${summary.scored_today} of ${cap}`}
          full={summary.scored_today >= cap}
        />
      ) : (
        <p className="queue-empty">{plural(summary.scored_today, 'job')} scored.</p>
      )}
      <dl className="forager-stats">
        <div>
          <dt>New jobs</dt>
          <dd>{summary.found_today}</dd>
        </div>
        <div>
          <dt>Strong matches</dt>
          <dd>
            {summary.strong_today > 0 ? <a href={pageHref('jobs')}>{summary.strong_today}</a> : summary.strong_today}
          </dd>
        </div>
      </dl>
      <p className="forager-note">{summary.resting ?? nextCheck(summary, now)}</p>
    </div>
  )
}

/**
 * The managed service's magpie: a personal forager. It looks for new jobs and scores them while
 * Pica is open (the visits of `useActivity`), and tells the user what it is doing for them: their
 * own running job, their place in line, or what it found today. It rests once today's scoring or
 * the month's AI allowance is used up. Click it for today's finds, your jobs and the allowance.
 */
export default function ForagerMascot() {
  const { status, error, fetchedAt } = useQueueStatus()
  const { summary, error: activityError } = useActivity()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)

  const current = status?.current ?? null
  const pending = status?.pending ?? []
  const pendingCount = status?.pending_count ?? 0
  const ahead = status?.ahead ?? 0
  const currentId = current?.job_id ?? null
  const busy = currentId !== null || pendingCount > 0
  const [celebrating, endCelebration] = useCelebration(busy, `${currentId}|${pendingCount}`, status != null && !error)
  const resting = summary?.resting ?? null

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false)
    }
    const esc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])

  let mood: Mood
  let title: string
  let sub: string
  if (error) {
    mood = 'error'
    title = "Can't reach the worker"
    sub = 'Retrying in a few seconds'
  } else if (!status) {
    mood = 'loading'
    title = 'Getting ready'
    sub = 'One moment'
  } else if (current) {
    mood = 'working'
    title = label(current)
    sub = pendingCount > 0 ? `Then ${plural(pendingCount, 'more job')}` : current.description
  } else if (pendingCount > 0) {
    mood = 'queued'
    title = 'In line'
    sub = ahead > 0 ? `${plural(ahead, 'job')} ahead of you` : 'Starting shortly'
  } else if (resting) {
    mood = 'idle' // the sunbed is too small to read at 40px: it shows in the panel
    title = 'Done for today'
    sub = summary?.allowance.blocked ? `Resting until ${dayOf(summary.allowance.resets_at)}` : 'More jobs tomorrow'
  } else {
    mood = 'idle'
    title = 'All caught up'
    sub = summary ? nextCheck(summary, fetchedAt) : 'Looking for new jobs'
  }
  if (celebrating && summary && summary.found_today > 0) {
    title = `Found ${summary.found_today} new today`
    sub = matches(summary.strong_today)
  }
  const stageMood: Mood = mood === 'idle' && resting ? 'weekend' : mood

  return (
    <div ref={root} className={`worker forager mood-${mood}`}>
      <button
        type="button"
        className="worker-toggle"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`Your job forager: ${title}. ${sub}`}
      >
        <span className="worker-bubble" key={title} aria-live="polite">
          <span className="worker-bubble-title">{title}</span>
          <span className="worker-bubble-sub" title={sub}>
            {sub}
          </span>
        </span>
        <span className="worker-avatar-wrap">
          <span className="worker-avatar">
            <Magpie mood={mood} size={40} celebrate={celebrating} onCelebrateEnd={endCelebration} />
          </span>
          {pendingCount > 0 && (
            <span className="worker-count" key={pendingCount}>
              {pendingCount}
            </span>
          )}
        </span>
      </button>

      {open && (
        <div className="worker-panel" role="dialog" aria-label="Your job forager">
          <div className="worker-panel-head">
            <span className="worker-stage">
              <Magpie mood={stageMood} size={72} celebrate={celebrating} />
            </span>
            <div>
              <h2>{title}</h2>
              <p>I look for new jobs and score them while Pica is open.</p>
            </div>
          </div>
          <div className="worker-panel-body">
            {(error || activityError) && <p className="error">{error ?? activityError}</p>}

            <h3>Today</h3>
            {summary ? <Today summary={summary} now={fetchedAt} /> : <p className="queue-empty">Loading…</p>}

            <h3>Your jobs {pendingCount > 0 && <span className="badge">{pendingCount}</span>}</h3>
            {current || pending.length > 0 ? (
              <ul className="queue-list">
                {current && <JobRow job={current} label={label(current)} running now={fetchedAt} />}
                {pending.map((job) => (
                  <JobRow key={job.job_id} job={job} label={label(job)} now={fetchedAt} />
                ))}
                {pendingCount > pending.length && (
                  <li className="queue-empty">And {pendingCount - pending.length} more</li>
                )}
              </ul>
            ) : (
              <p className="queue-empty">Nothing of yours is running or waiting.</p>
            )}
            {!current && ahead > 0 && (
              <p className="forager-note">Other people's jobs go first: {plural(ahead, 'job')} ahead of yours.</p>
            )}

            {summary && (
              <>
                <h3>AI allowance</h3>
                <AllowanceMeter allowance={summary.allowance} />
                <p className="forager-note">
                  <a href={pageHref('cost')}>See what it was spent on</a>
                </p>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
