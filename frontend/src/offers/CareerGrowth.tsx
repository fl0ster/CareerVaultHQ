import { useEffect, useRef, useState } from 'react'
import { RefreshCw, TrendingUp } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { useLlm, useLlmStatus } from '../llm/store.ts'
import { ACCEPTED_STATUS, type Application, CLOSED_STATUS, DECLINED_STATUS, REJECTED_STATUS, applicationsApi } from '../applications/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'

type Props = {
  application: Application
  /** This offer has the highest current score among the offers. */
  leads?: boolean
  /** No tile or label, only the magpie and its bubble, with the score above them: for a page about
   * this one application. Not for a `dl`. A rejected or closed application without one shows nothing. */
  plain?: boolean
  onChange: (updated: Application) => void
}

/** The call the recommendation opens with, as the worker's prompt asks: "Recommended:",
 * "Not recommended:", "Recommended with caution as a second role:"... */
const CALL = /^(?:not )?recommended\b[^:.]{0,50}:/i

/**
 * The role assessed as a career move: a 1-10 score with its direction ("Step up") and a short
 * recommendation, made by the worker when the application reaches the offer stage. Asks for it itself when shown
 * without one, and again when the work history changed since. Said by the magpie, as a recommendation to weigh,
 * not a judgement.
 */
export default function CareerGrowth({ application, leads = false, plain = false, onChange }: Props) {
  const growth = application.career_growth
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Missing or outdated: asked for without the user, once per result shown. A failed assessment is
  // left for them to try again (every attempt costs money), and one of an answered offer stays as
  // it was: an accepted role becomes part of the work history itself.
  const llmStatus = useLlmStatus()
  const closed = application.status?.key === REJECTED_STATUS || application.status?.key === CLOSED_STATUS
  const answered = application.status?.key === ACCEPTED_STATUS || application.status?.key === DECLINED_STATUS
  const outdated = growth?.status === 'done' && growth.outdated && !answered
  const ask = (!growth || outdated) && !closed && llmStatus?.available === true
  const resultKey = growth?.generated_at ?? 'none'
  const asked = useRef<string | null>(null)
  useEffect(() => {
    if (!ask || asked.current === resultKey) return
    asked.current = resultKey
    applicationsApi
      .reassessCareerGrowth(application.id, { ifNeeded: true })
      .then(onChange)
      .catch((e) => setError(describeError(e)))
  }, [ask, resultKey, application.id, onChange])

  const reassess = async () => {
    setBusy(true)
    setError(null)
    try {
      onChange(await applicationsApi.reassessCareerGrowth(application.id))
    } catch (e) {
      setError(describeError(e))
    } finally {
      setBusy(false)
    }
  }

  if (plain && closed && !growth) return null

  const queued = growth?.status === 'queued' || (ask && !error)
  const hasResult = growth?.score != null
  const stale = hasResult && (growth.outdated || queued)
  const recommendation = growth?.recommendation ?? ''
  const call = CALL.exec(recommendation)?.[0] ?? ''

  const action = (label: string) => (
    <button
      type="button"
      className="offer-growth-action"
      onClick={() => void reassess()}
      disabled={busy || !llm.available}
      title={llm.message ?? undefined}
    >
      <RefreshCw size={13} aria-hidden="true" className={busy ? 'spin' : undefined} />
      {busy ? 'Queuing…' : label}
    </button>
  )

  const score = hasResult && (
    <span className="offer-growth-score">
      {plain && <span className="sr-only">Career growth:</span>}
      <span className="offer-growth-number">
        {growth.score}
        <span className="offer-growth-of">/10</span>
      </span>
      {growth.verdict}
    </span>
  )

  const body = (
    <>
      {hasResult ? (
        <div className="offer-growth-said">
          {plain && score}
          <MagpieSays>
            <p className="offer-growth-text">
              {call && <strong className="offer-growth-call">{call}</strong>}
              {recommendation.slice(call.length)}
            </p>
          </MagpieSays>
        </div>
      ) : queued ? (
        <MagpieSays>
          <p className="offer-growth-pending" aria-live="polite">
            Weighing this role against your work history…
            <span className="offer-growth-skeleton" aria-hidden="true" />
          </p>
        </MagpieSays>
      ) : null}

      <p className="offer-growth-foot muted">
        {queued && hasResult ? (
          <span aria-live="polite">Your work history changed: reassessing…</span>
        ) : growth?.status === 'failed' ? (
          <>
            <span>Could not assess this role{growth.error ? ` (${growth.error})` : ''}.</span>
            {action('Retry')}
          </>
        ) : growth?.outdated ? (
          <>
            <span>Your work history changed since this was made.</span>
            {action('Reassess')}
          </>
        ) : !growth && !queued ? (
          <>
            <span>{plain ? 'No career growth assessment yet.' : 'No assessment yet.'}</span>
            {action('Assess')}
          </>
        ) : null}
      </p>
      {error && <p className="error">{error}</p>}
    </>
  )

  const className = `offer-growth${stale ? ' stale' : ''}`
  if (plain) return <div className={`${className} plain`}>{body}</div>

  return (
    <div className={`offer-fact ${className} wide`} data-no-open>
      <dt className="offer-fact-label">
        <TrendingUp size={13} aria-hidden="true" />
        Career growth
        {leads && <span className="offer-lead">Highest</span>}
        {score}
      </dt>
      <dd>{body}</dd>
    </div>
  )
}
