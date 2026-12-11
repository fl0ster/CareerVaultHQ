import { useEffect, useRef, useState } from 'react'
import { Globe, MapPin, RefreshCw, TrendingUp } from 'lucide-react'
import { WORK_MODES, type WorkMode } from '../applications/api.ts'
import {
  type CandidateDetails,
  type CandidateDetailsInput,
  candidateDetailsApi,
  DEFAULT_GROWTH_REACH,
  GROWTH_REACH_LABELS,
} from '../candidate-profile/api.ts'
import { candidateDetailsStore, loadCandidateDetails } from '../candidate-profile/store.ts'
import { describeError } from '../cv/api.ts'
import { QUEUE_JOB_FINISHED, queueApi } from '../queue/api.ts'
import { useStore } from '../shell/store.ts'
import { jobsApi } from './api.ts'
import { COUNTRIES, findCountry, flagOf } from './countries.ts'
import { MODE_ICONS } from './workModeIcons.ts'
import { useLlm } from '../llm/store.ts'
import ErrorState from '../mascot/ErrorState.tsx'

/** Delay before a slider change is saved, so dragging it sends one request. */
const SAVE_DELAY_MS = 400

/** How often a running re-score is checked for completion. */
const RESCORE_POLL_MS = 1500

/** localStorage key of the settings the newest jobs were last scored with (`settingsKey`). */
const SCORED_KEY = 'jobs.matchingScoredWith'

function readScored(): string | null {
  try {
    return window.localStorage.getItem(SCORED_KEY)
  } catch {
    return null
  }
}

function writeScored(key: string) {
  try {
    window.localStorage.setItem(SCORED_KEY, key)
  } catch {
    // Storage blocked: the re-score button just shows again after a reload.
  }
}

type Matching = Pick<CandidateDetailsInput, 'growth_reach' | 'work_modes' | 'country'>

function current(details: CandidateDetails | null | undefined): Matching {
  return {
    growth_reach: details?.growth_reach ?? DEFAULT_GROWTH_REACH,
    work_modes: details?.work_modes ?? WORK_MODES.map((m) => m.key),
    country: details?.country ?? '',
  }
}

const settingsKey = (m: Matching) =>
  `${m.growth_reach}|${[...m.work_modes].sort().join(',')}|${m.country.trim().toLowerCase()}`

/** The full PUT body: the saved details with `matching` applied. Blank fields only when nothing
 * was saved yet (`null`); never called before the details are loaded, or it would wipe them. */
function toInput(details: CandidateDetails | null, matching: Matching): CandidateDetailsInput {
  if (details === null) {
    return {
      first_name: '', last_name: '', email: '', phone: '', website: '', github: '', linkedin: '',
      location: '', photo: '', languages: [], ...matching,
    }
  }
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { id, created_at, updated_at, ...input } = details
  return { ...input, ...matching }
}

/** The job-matching settings as icons next to the jobs search; clicking opens a popup to change
 * them and to re-score the newest jobs with them. */
export default function MatchingSettings({
  onRescoreStart,
  onRescored,
}: {
  /** A re-score was queued for these jobs. */
  onRescoreStart: (jobIds: number[]) => void
  /** The queued re-score finished (or failed): time to reload. */
  onRescored: () => void
}) {
  const details = useStore(candidateDetailsStore)
  const saved = current(details)
  const llm = useLlm()
  const [draft, setDraft] = useState<Matching | null>(null)
  const shown = draft ?? saved
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  // Bumped by Try again; the details are (re)loaded on every change.
  const [attempt, setAttempt] = useState(0)
  const [rescoreJob, setRescoreJob] = useState<string | null>(null)
  const dialogRef = useRef<HTMLDialogElement>(null)
  // Settings the newest jobs were last scored with; the first settings seen count as scored.
  const [scoredWith, setScoredWith] = useState(readScored)
  const savedKey = settingsKey(saved)
  const pending = scoredWith !== null && settingsKey(shown) !== scoredWith

  useEffect(() => {
    loadCandidateDetails().then(
      (d) => {
        setLoadError(null)
        if (readScored() !== null) return
        writeScored(settingsKey(current(d)))
        setScoredWith(settingsKey(current(d)))
      },
      (e) => setLoadError(`Could not load the matching settings: ${describeError(e)}`),
    )
  }, [attempt])

  useEffect(() => {
    const dialog = dialogRef.current
    if (open && dialog && !dialog.open) dialog.showModal()
  }, [open])

  // Save the draft shortly after the last change.
  useEffect(() => {
    if (!draft) return
    const timer = window.setTimeout(() => {
      const loaded = candidateDetailsStore.get()
      if (loaded === undefined) {
        setError('Could not save: the personal details are not loaded yet.')
        return
      }
      candidateDetailsApi.save(toInput(loaded, draft)).then(
        (d) => {
          candidateDetailsStore.set(d)
          setDraft((prev) => (prev === draft ? null : prev)) // keep changes made while saving
          setError(null)
        },
        (e) => setError(`Could not save: ${describeError(e)}`),
      )
    }, SAVE_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [draft])

  // The re-score is done once its worker job has left the queue. Polled here rather than only
  // on QUEUE_JOB_FINISHED: a cached re-score can start and finish between two shared polls.
  useEffect(() => {
    if (!rescoreJob) return
    let done = false
    const check = () =>
      queueApi.status().then((q) => {
        const ids = [q.current?.job_id, ...q.pending.map((j) => j.job_id)]
        if (done || ids.includes(rescoreJob)) return
        done = true
        setRescoreJob(null)
        onRescored()
      }, () => {})
    void check()
    const timer = window.setInterval(check, RESCORE_POLL_MS)
    window.addEventListener(QUEUE_JOB_FINISHED, check)
    return () => {
      done = true
      window.clearInterval(timer)
      window.removeEventListener(QUEUE_JOB_FINISHED, check)
    }
  }, [rescoreJob, onRescored])

  const toggleMode = (mode: WorkMode, on: boolean) => {
    const modes = new Set(shown.work_modes)
    if (on) modes.add(mode)
    else modes.delete(mode)
    setDraft({ ...shown, work_modes: WORK_MODES.map((m) => m.key).filter((m) => modes.has(m)) })
  }

  const rescore = async () => {
    setError(null)
    try {
      const { rq_job_id, job_ids } = await jobsApi.rescoreRecent()
      setRescoreJob(rq_job_id)
      writeScored(savedKey)
      setScoredWith(savedKey)
      onRescoreStart(job_ids)
      close()
    } catch (e) {
      setError(`Could not start re-scoring: ${describeError(e)}`)
    }
  }

  const close = () => {
    dialogRef.current?.close()
    setOpen(false)
  }

  const modeNames = WORK_MODES.filter((m) => shown.work_modes.includes(m.key)).map((m) => m.label)
  const country = findCountry(shown.country)
  const where = country?.name ?? (shown.country || 'anywhere in the world')
  // The place as one icon: the country's flag, the globe for anywhere, a pin for an unlisted value.
  const place = (size: number) =>
    country ? (
      <span className="match-flag">{flagOf(country.code)}</span>
    ) : shown.country ? (
      <MapPin size={size} />
    ) : (
      <Globe size={size} />
    )
  const summary = `Job matching: ${modeNames.join(', ') || 'no work modes'}; career growth ${GROWTH_REACH_LABELS[shown.growth_reach]}; candidates from ${where}`

  return (
    <>
      <button
        type="button"
        className="match-chip"
        onClick={() => setOpen(true)}
        // Saving needs the loaded details (the PUT replaces all of them).
        disabled={details === undefined}
        title={details === undefined ? (error ?? 'Loading…') : summary}
        aria-label={details === undefined ? (error ?? 'Job matching: loading') : summary}
      >
        <span className="match-chip-modes" aria-hidden="true">
          {WORK_MODES.map((m) => {
            const Icon = MODE_ICONS[m.key]
            return <Icon key={m.key} size={16} className={shown.work_modes.includes(m.key) ? 'on' : 'off'} />
          })}
        </span>
        <span className="match-chip-growth" aria-hidden="true">
          <TrendingUp size={16} />
          <span className="match-pips">
            {GROWTH_REACH_LABELS.map((_, i) => (
              <span key={i} className={i <= shown.growth_reach ? 'on' : undefined} />
            ))}
          </span>
        </span>
        <span className="match-chip-place" aria-hidden="true">
          {place(16)}
        </span>
        {rescoreJob &&<RefreshCw size={14} className="match-spin" aria-hidden="true" />}
      </button>

      {open && (
        <dialog
          ref={dialogRef}
          className="company-dialog match-dialog"
          onClose={() => setOpen(false)}
          onClick={(e) => e.target === dialogRef.current && close()}
          aria-labelledby="match-dialog-title"
        >
          <header className="company-dialog-head">
            <h2 id="match-dialog-title">Job matching</h2>
            <button type="button" className="secondary small company-dialog-close" onClick={close} aria-label="Close">
              ✕
            </button>
          </header>
          <div className="company-dialog-body match-body">
            <div className="match-growth">
              <span className="match-head">
                Career growth
                <output className="match-value" htmlFor="match-growth-range">
                  {GROWTH_REACH_LABELS[shown.growth_reach]}
                </output>
              </span>
              <input
                id="match-growth-range"
                aria-label="Career growth"
                type="range"
                min={0}
                max={GROWTH_REACH_LABELS.length - 1}
                step={1}
                value={shown.growth_reach}
                onChange={(e) => setDraft({ ...shown, growth_reach: Number(e.target.value) })}
                aria-valuetext={GROWTH_REACH_LABELS[shown.growth_reach]}
              />
              <span className="match-ends" aria-hidden="true">
                <span>Current skills</span>
                <span>Reskilling</span>
              </span>
            </div>

            <div className="match-modes" role="group" aria-labelledby="match-modes-label">
              <span id="match-modes-label" className="match-head">Work modes</span>
              <div className="match-modes-options">
                {WORK_MODES.map((m) => {
                  const Icon = MODE_ICONS[m.key]
                  const on = shown.work_modes.includes(m.key)
                  return (
                    <button
                      key={m.key}
                      type="button"
                      className="match-mode"
                      aria-pressed={on}
                      onClick={() => toggleMode(m.key, !on)}
                    >
                      <Icon size={20} aria-hidden="true" />
                      {m.label}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="match-place">
              <span id="match-place-label" className="match-head">Candidate location</span>
              <div className="match-place-row">
                <select
                  value={country?.name ?? shown.country}
                  onChange={(e) => setDraft({ ...shown, country: e.target.value })}
                  aria-labelledby="match-place-label"
                >
                  <option value="">Anywhere in the world</option>
                  {/* An older free-text value stays selectable until another country is picked. */}
                  {shown.country && !country && <option value={shown.country}>{shown.country}</option>}
                  {COUNTRIES.map((c) => (
                    <option key={c.code} value={c.name}>
                      {flagOf(c.code)} {c.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <p className="match-hint">
              Applies to newly scored jobs. Unselected work modes, and jobs that only hire outside your country, score 0.
            </p>

            {(pending || rescoreJob) && (
              <button
                type="button"
                className="match-rescore"
                onClick={() => void rescore()}
                disabled={!!rescoreJob || !!draft || !llm.available}
                title={llm.message ?? undefined}
              >
                <RefreshCw size={16} aria-hidden="true" className={rescoreJob ? 'match-spin' : undefined} />
                {rescoreJob ? 'Re-scoring…' : 'Re-score last 50 jobs'}
              </button>
            )}

            <ErrorState variant="inline" errors={loadError} onRetry={() => setAttempt((a) => a + 1)} />
            {error && <p className="error">{error}</p>}
          </div>
        </dialog>
      )}
    </>
  )
}
