import { useState } from 'react'
import { RefreshCw, Sparkles, TrendingUp } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { useLlm } from '../llm/store.ts'
import { type Application, applicationsApi } from '../applications/api.ts'

type Props = {
  application: Application
  /** This offer has the highest current score among the offers. */
  leads: boolean
  onChange: (updated: Application) => void
}

const SEGMENTS = 10

/**
 * The offered role assessed as a career move: a 1-10 score with its verdict and a short
 * recommendation, made by the worker when the application reached the offer stage. Shown as
 * a recommendation to weigh, not a judgement.
 */
export default function CareerGrowth({ application, leads, onChange }: Props) {
  const growth = application.career_growth
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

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

  const queued = growth?.status === 'queued'
  const hasResult = growth?.score != null
  const stale = hasResult && (growth.outdated || queued)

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

  return (
    <div className={`offer-fact offer-growth wide${stale ? ' stale' : ''}`} data-no-open>
      <dt className="offer-fact-label">
        <TrendingUp size={13} aria-hidden="true" />
        Career growth
        {leads && <span className="offer-lead">Highest</span>}
      </dt>
      <dd>
        {hasResult ? (
          <>
            <div className="offer-growth-score">
              <span className="offer-growth-number">
                {growth.score}
                <span className="offer-growth-of">/10</span>
              </span>
              <span className="offer-growth-verdict">{growth.verdict}</span>
              <span
                className="offer-growth-meter"
                role="meter"
                aria-valuemin={1}
                aria-valuemax={SEGMENTS}
                aria-valuenow={growth.score!}
                aria-label={`Career growth ${growth.score} of ${SEGMENTS}`}
              >
                {Array.from({ length: SEGMENTS }, (_, i) => (
                  <span key={i} className={i < growth.score! ? 'on' : undefined} />
                ))}
              </span>
            </div>
            <p className="offer-growth-text">
              <span className="offer-growth-kicker">
                <Sparkles size={12} aria-hidden="true" />
                Recommendation
              </span>
              {growth.recommendation}
            </p>
          </>
        ) : queued ? (
          <p className="offer-growth-pending" aria-live="polite">
            <span className="offer-growth-skeleton" aria-hidden="true" />
            Assessing this role against your work history…
          </p>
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
          ) : !growth ? (
            <>
              <span>No assessment yet.</span>
              {action('Assess')}
            </>
          ) : hasResult ? (
            <span>An AI recommendation based on your work history, to weigh alongside your own view.</span>
          ) : null}
        </p>
        {error && <p className="error">{error}</p>}
      </dd>
    </div>
  )
}
