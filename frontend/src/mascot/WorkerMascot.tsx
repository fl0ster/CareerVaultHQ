import { useEffect, useRef, useState } from 'react'
import Magpie, { type Mood } from './Magpie.tsx'
import JobTicker from './JobTicker.tsx'
import { useQueueStatus } from '../queue/useQueueStatus.ts'
import type { QueueJob } from '../queue/api.ts'
import { jobCompany, jobLabel, jobTitle, kindLabel } from '../queue/labels.ts'
import { useLlmStatus } from '../llm/store.ts'
import { pageHref } from '../shell/nav.ts'

const CELEBRATE_DELAY_MS = 2000

function elapsed(iso: string | null | undefined, now: number): string | null {
  if (!iso) return null
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  return `${minutes}m ${seconds % 60}s`
}

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? '' : 's'}`
}

function JobRow({ job, running, now }: { job: QueueJob; running?: boolean; now: number }) {
  const since = elapsed(running ? job.started_at : job.enqueued_at, now)
  return (
    <li className={running ? 'queue-job running' : 'queue-job'}>
      {running && <span className="spinner" aria-hidden="true" />}
      <span className="queue-kind">{kindLabel(job)}</span>
      <span className="queue-desc" title={jobLabel(job)}>
        {jobLabel(job)}
      </span>
      {since && <span className="queue-time">{running ? `Running for ${since}` : `Waiting for ${since}`}</span>}
    </li>
  )
}

function resetDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

/**
 * Background worker status, told by the magpie: it works while a job runs, eyes the
 * sun and moon passing while jobs wait (or the first status loads), hops once all queued jobs are finished and frets when the worker is unreachable.
 * It goes hungry once this month's LLM allowance is used up: AI features are paused until it resets or is raised.
 * Click it for the current and pending jobs, and for why AI features are off. While a job offer
 * is scored the pill names it, and the jobs still to come ride in from the left (`JobTicker`).
 */
export default function WorkerMascot() {
  const { status, error, fetchedAt } = useQueueStatus()
  const llm = useLlmStatus()
  const hungry = llm?.reason === 'allowance_exhausted'
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)

  const current = status?.current ?? null
  const pending = status?.pending ?? []
  const pendingCount = status?.pending_count ?? 0
  const currentTitle = current ? jobTitle(current) : null

  // Celebrate once the whole batch is done: wait for the queue to stay empty for a moment so
  // jobs scheduled back-to-back don't trigger a celebration after each one.
  const currentId = current?.job_id ?? null
  const busy = currentId !== null || pendingCount > 0
  const hasStatus = status != null
  const hadWork = useRef(false)
  const [celebrating, setCelebrating] = useState(false)
  const [prevBusyKey, setPrevBusyKey] = useState(`${currentId}|${pendingCount}`)
  const busyKey = `${currentId}|${pendingCount}`
  if (busyKey !== prevBusyKey) {
    setPrevBusyKey(busyKey)
    // The queue changed: drop any celebration in progress.
    if (celebrating) setCelebrating(false)
  }

  useEffect(() => {
    if (busy) {
      hadWork.current = true
      return
    }
    if (!hadWork.current || !hasStatus || error) return
    const timer = setTimeout(() => {
      hadWork.current = false
      setCelebrating(true)
    }, CELEBRATE_DELAY_MS)
    return () => clearTimeout(timer)
  }, [busy, busyKey, hasStatus, error])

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
  /** A small first line above the title in the pill ("Evaluating" a job offer, "Working on" another task). */
  let eyebrow: string | null = null
  /** The pill's title, when it differs from the panel's (its eyebrow already says part of it). */
  let bubbleTitle: string | null = null
  if (error) {
    mood = 'error'
    title = "Can't reach the worker"
    sub = 'Retrying in a few seconds'
  } else if (hungry) {
    mood = 'hungry'
    title = 'Out of LLM allowance'
    sub = `AI features paused until ${resetDate(llm.resets_at)}`
  } else if (!status) {
    mood = 'waiting'
    title = 'Checking on the worker'
    sub = 'One moment'
  } else if (current && currentTitle) {
    // Evaluating a job offer: its title is what the user wants to read.
    mood = 'working'
    title = currentTitle
    eyebrow = kindLabel(current)
    const company = jobCompany(current)
    sub = company ? `${kindLabel(current)} · ${company}` : kindLabel(current)
  } else if (current) {
    mood = 'working'
    title = `Working on ${kindLabel(current)}`
    // Two lines in the pill, so the task's name isn't cut off after "Working on".
    eyebrow = 'Working on'
    bubbleTitle = kindLabel(current)
    sub = pendingCount > 0 ? `${plural(pendingCount, 'job')} waiting after this` : current.description
  } else if (pendingCount > 0) {
    mood = 'waiting'
    title = `${plural(pendingCount, 'job')} waiting`
    sub = 'Starting shortly'
  } else {
    mood = 'idle'
    title = 'All quiet'
    sub = 'Nothing in the queue'
  }

  return (
    <div ref={root} className={`worker mood-${mood}`}>
      <JobTicker pending={error ? [] : pending} />
      <button
        type="button"
        className="worker-toggle"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`Background jobs: ${title}. ${sub}`}
      >
        <span className="worker-bubble" key={title} aria-live="polite">
          {/* One line (two while working on a job); the rest, and the full title, is in the tooltip and the panel. */}
          {eyebrow && <span className="worker-bubble-eyebrow">{eyebrow}</span>}
          <span className={eyebrow ? 'worker-bubble-title job' : 'worker-bubble-title'} title={`${title}: ${sub}`}>
            {bubbleTitle ?? title}
          </span>
          <span className="sr-only">{sub}</span>
        </span>
        <span className="worker-avatar-wrap">
          <span className="worker-avatar">
            <Magpie
              mood={mood}
              size={40}
              celebrate={celebrating}
              onCelebrateEnd={() => setCelebrating(false)}
            />
          </span>
          {pendingCount > 0 && (
            <span className="worker-count" key={pendingCount}>
              {pendingCount}
            </span>
          )}
        </span>
      </button>

      {open && (
        <div className="worker-panel" role="dialog" aria-label="Background jobs">
          <div className="worker-panel-head">
            <span className="worker-stage">
              <Magpie mood={mood} size={72} celebrate={celebrating} />
            </span>
            <div>
              <h2>{title}</h2>
              <p>{sub}</p>
            </div>
          </div>
          <div className="worker-panel-body">
            {error && <p className="error">{error}</p>}
            {llm && !llm.available && (
              <div className="worker-llm">
                <p>
                  {hungry
                    ? "This month's LLM allowance is used up, so AI features (CV generation, job scoring, journal summaries) are paused."
                    : 'No OpenRouter API key is configured, so AI features (CV generation, job scoring, journal summaries) are off.'}{' '}
                  Your journal, work history and application statuses work as usual.
                </p>
                <a href={pageHref('cost')} onClick={() => setOpen(false)}>
                  {hungry && llm.editable ? 'Raise the allowance in Settings → Cost' : 'Open Settings → Cost'}
                </a>
              </div>
            )}

            {/* Sections only when they hold something: the header already says when the queue is empty. */}
            {current && (
              <>
                <h3>Running now</h3>
                <ul className="queue-list">
                  <JobRow job={current} running now={fetchedAt} />
                </ul>
              </>
            )}

            {pending.length > 0 && (
              <>
                <h3>
                  Waiting <span className="badge">{pendingCount}</span>
                </h3>
                <ul className="queue-list">
                  {pending.map((job) => (
                    <JobRow key={job.job_id} job={job} now={fetchedAt} />
                  ))}
                  {pendingCount > pending.length && (
                    <li className="queue-empty">And {pendingCount - pending.length} more</li>
                  )}
                </ul>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
