import { useState } from 'react'
import { RefreshCw, TrendingUp } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { useLlm } from '../llm/store.ts'
import { type Application, applicationsApi } from '../applications/api.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'

type Props = {
  application: Application
  /** This offer has the highest current score among the offers. */
  leads: boolean
  onChange: (updated: Application) => void
}

/** The call the recommendation opens with, as the worker's prompt asks: "Recommended:",
 * "Not recommended:", "Recommended with caution as a second role:"... */
const CALL = /^((not )?recommended\b[^:.]{0,50}):\s*/i

/** The recommendation split into its call, with a tone, and the reasons; the call is null when
 * the text does not open with one. */
function splitCall(text: string) {
  const m = CALL.exec(text)
  if (!m) return { call: null, tone: null, reasons: text }
  const rest = text.slice(m[0].length)
  return {
    call: m[1],
    tone: m[2] ? 'no' : /caution/i.test(m[1]) ? 'caution' : 'yes',
    reasons: rest.charAt(0).toUpperCase() + rest.slice(1),
  }
}

/**
 * The offered role assessed as a career move: a 1-10 score with its direction ("Step up") and a
 * short recommendation, made by the worker when the application reached the offer stage. Said by the
 * magpie, as a recommendation to weigh, not a judgement.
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
  const { call, tone, reasons } = splitCall(growth?.recommendation ?? '')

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
        {hasResult && (
          <span className="offer-growth-score">
            <span className="offer-growth-number">
              {growth.score}
              <span className="offer-growth-of">/10</span>
            </span>
            {growth.verdict}
          </span>
        )}
      </dt>
      <dd>
        {hasResult ? (
          <MagpieSays>
            <p className="offer-growth-text">
              {call && (
                <>
                  <strong className={`offer-growth-call ${tone}`}>{call}</strong>{' '}
                </>
              )}
              {reasons}
            </p>
          </MagpieSays>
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
          ) : !growth ? (
            <>
              <span>No assessment yet.</span>
              {action('Assess')}
            </>
          ) : null}
        </p>
        {error && <p className="error">{error}</p>}
      </dd>
    </div>
  )
}
