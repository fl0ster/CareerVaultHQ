import { useEffect, useRef, useState } from 'react'
import { Building2, House, RefreshCw, Shuffle, TrendingUp } from 'lucide-react'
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

const MODE_ICONS = { remote: House, hybrid: Shuffle, office: Building2 } as const

/** Delay before a slider change is saved, so dragging it sends one request. */
const SAVE_DELAY_MS = 400

type Matching = Pick<CandidateDetailsInput, 'growth_reach' | 'work_modes'>

function current(details: CandidateDetails | null | undefined): Matching {
  return {
    growth_reach: details?.growth_reach ?? DEFAULT_GROWTH_REACH,
    work_modes: details?.work_modes ?? WORK_MODES.map((m) => m.key),
  }
}

function toInput(details: CandidateDetails | null | undefined, matching: Matching): CandidateDetailsInput {
  if (!details) {
    return {
      first_name: '', last_name: '', email: '', phone: '', website: '', github: '', linkedin: '',
      location: '', country: '', photo: '', languages: [], ...matching,
    }
  }
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { id, created_at, updated_at, ...input } = details
  return { ...input, ...matching }
}

/** The job-matching settings as icons next to the jobs search; clicking opens a popup to change
 * them and to re-score the newest jobs with them. */
export default function MatchingSettings({ onRescored }: { onRescored: () => void }) {
  const details = useStore(candidateDetailsStore)
  const saved = current(details)
  const [draft, setDraft] = useState<Matching | null>(null)
  const shown = draft ?? saved
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [rescoreJob, setRescoreJob] = useState<string | null>(null)
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    loadCandidateDetails().catch((e) => setError(`Could not load the matching settings: ${describeError(e)}`))
  }, [])

  useEffect(() => {
    const dialog = dialogRef.current
    if (open && dialog && !dialog.open) dialog.showModal()
  }, [open])

  // Save the draft shortly after the last change.
  useEffect(() => {
    if (!draft) return
    const timer = window.setTimeout(() => {
      candidateDetailsApi.save(toInput(candidateDetailsStore.get(), draft)).then(
        (d) => {
          candidateDetailsStore.set(d)
          setDraft(null)
          setError(null)
        },
        (e) => setError(`Could not save: ${describeError(e)}`),
      )
    }, SAVE_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [draft])

  // The re-score is done once its worker job has left the queue.
  useEffect(() => {
    if (!rescoreJob) return
    const check = () =>
      queueApi.status().then((q) => {
        const ids = [q.current?.job_id, ...q.pending.map((j) => j.job_id)]
        if (ids.includes(rescoreJob)) return
        setRescoreJob(null)
        onRescored()
      }, () => {})
    window.addEventListener(QUEUE_JOB_FINISHED, check)
    return () => window.removeEventListener(QUEUE_JOB_FINISHED, check)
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
      setRescoreJob((await jobsApi.rescoreRecent()).rq_job_id)
    } catch (e) {
      setError(`Could not start re-scoring: ${describeError(e)}`)
    }
  }

  const close = () => {
    dialogRef.current?.close()
    setOpen(false)
  }

  const modeNames = WORK_MODES.filter((m) => shown.work_modes.includes(m.key)).map((m) => m.label)
  const summary = `Job matching: ${modeNames.join(', ') || 'no work modes'}; career growth ${GROWTH_REACH_LABELS[shown.growth_reach]}`

  return (
    <>
      <button type="button" className="match-chip" onClick={() => setOpen(true)} title={summary} aria-label={summary}>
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
        {rescoreJob && <RefreshCw size={14} className="match-spin" aria-hidden="true" />}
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
            <div className="company-dialog-title">
              <h2 id="match-dialog-title">Job matching</h2>
              <p className="match-hint">Applies to jobs scored from now on; existing scores are kept until re-scored.</p>
            </div>
            <button type="button" className="secondary small company-dialog-close" onClick={close} aria-label="Close">
              ✕
            </button>
          </header>
          <div className="company-dialog-body match-body">
            <label className="match-growth">
              <span className="match-head">
                Career growth
                <output className="match-value" htmlFor="match-growth-range">
                  {GROWTH_REACH_LABELS[shown.growth_reach]}
                </output>
              </span>
              <input
                id="match-growth-range"
                type="range"
                min={0}
                max={GROWTH_REACH_LABELS.length - 1}
                step={1}
                value={shown.growth_reach}
                onChange={(e) => setDraft({ ...shown, growth_reach: Number(e.target.value) })}
                aria-valuetext={GROWTH_REACH_LABELS[shown.growth_reach]}
                aria-describedby="match-growth-hint"
              />
              <span className="match-ends" aria-hidden="true">
                <span>Roles for my current skills</span>
                <span>Roles my experience transfers to</span>
              </span>
              <span id="match-growth-hint" className="match-hint">
                Left: only roles that match your skillset exactly. Right: also roles where your experience
                transfers or the missing skills could be picked up quickly.
              </span>
            </label>

            <div className="match-modes" role="group" aria-labelledby="match-modes-label" aria-describedby="match-modes-hint">
              <span id="match-modes-label" className="match-head">Work modes</span>
              <div className="match-modes-options">
                {WORK_MODES.map((m) => {
                  const Icon = MODE_ICONS[m.key]
                  return (
                    <label key={m.key} className="match-check">
                      <input
                        type="checkbox"
                        checked={shown.work_modes.includes(m.key)}
                        onChange={(e) => toggleMode(m.key, e.target.checked)}
                      />
                      <Icon size={16} aria-hidden="true" />
                      {m.label}
                    </label>
                  )
                })}
              </div>
              <span id="match-modes-hint" className="match-hint">
                Jobs with an unchecked work mode are scored 0. Jobs that don't state one are still scored.
              </span>
            </div>

            <div className="match-rescore">
              <button type="button" className="secondary small" onClick={() => void rescore()} disabled={!!rescoreJob || !!draft}>
                <RefreshCw size={14} aria-hidden="true" className={rescoreJob ? 'match-spin' : undefined} />
                {rescoreJob ? 'Re-scoring…' : 'Re-score last 50 jobs'}
              </button>
              <span className="match-hint">
                Optional. Scores made earlier with the same settings are reused, so switching back costs nothing.
              </span>
            </div>

            {error && <p className="error">{error}</p>}
          </div>
        </dialog>
      )}
    </>
  )
}
