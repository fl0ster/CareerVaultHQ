import { useState } from 'react'
import type { LlmStatus } from '../llm/api.ts'
import { saveAllowance, useLlmStatus } from '../llm/store.ts'
import { formatCount, formatUsd } from './format.ts'

type Draft = { enabled: boolean; amount: string }

const fromStatus = (s: LlmStatus): Draft => ({
  enabled: s.allowance_enabled,
  amount: s.monthly_limit_usd == null ? '' : String(s.monthly_limit_usd),
})

const resetDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long', timeZone: 'UTC' })

/**
 * This month's spend against the monthly LLM allowance, and (self-hosted) the switch and
 * amount for it. Once spend reaches the allowance every AI feature pauses until the 1st of
 * next month (UTC) or until the allowance is raised; the rest of the app keeps working.
 */
export default function AllowanceCard() {
  const status = useLlmStatus()
  if (status?.mode === 'tokens') return <TokenAllowanceCard status={status} />
  return <MonthlyAllowanceCard />
}

/**
 * Managed service: the tokens an administrator granted against every token used so far. They
 * never renew; once used up, AI features pause until the administrator grants more.
 */
function TokenAllowanceCard({ status }: { status: LlmStatus }) {
  const granted = status.tokens_granted ?? 0
  const used = status.tokens_used
  const share = granted > 0 ? Math.min(1, used / granted) : 1
  const exhausted = status.reason === 'allowance_exhausted'
  return (
    <section className={`cost-allowance${exhausted ? ' exhausted' : ''}`} aria-labelledby="cost-allowance-title">
      <header className="cost-allowance-head">
        <h2 id="cost-allowance-title">Token allowance</h2>
        <span className={`cost-allowance-state ${exhausted ? 'used' : 'on'}`}>{exhausted ? 'Used up' : 'On'}</span>
      </header>
      <div className="cost-allowance-body">
        <div className="cost-allowance-usage">
          <span className="cost-tile-label">Tokens used</span>
          <p className="cost-allowance-figure">
            <span className="cost-tile-value">{formatCount(used)}</span>
            <span className="muted">of {formatCount(granted)}</span>
          </p>
          <div
            className="cost-allowance-meter"
            role="meter"
            aria-label="Share of your token allowance used"
            aria-valuemin={0}
            aria-valuemax={granted}
            aria-valuenow={Math.min(used, granted)}
          >
            <span style={{ width: `${share * 100}%` }} />
          </div>
          <p className="muted cost-allowance-meta">
            {formatCount(Math.max(0, granted - used))} tokens left · they don&apos;t renew
          </p>
        </div>
        <p className="muted cost-allowance-help">
          Your tokens are granted by the administrator. When they run out, AI features pause until more are granted.
          Your journal, work history and applications keep working.
        </p>
      </div>
      {exhausted && (
        <p className="cost-allowance-note" role="status">
          Your tokens are used up: CV generation, job scoring and journal summaries are paused until the administrator
          grants more.
        </p>
      )}
    </section>
  )
}

/** Self-hosted: this month's spend against the monthly USD allowance, with its switch and amount. */
function MonthlyAllowanceCard() {
  const status = useLlmStatus()
  // Null while nothing is edited: the form then shows the saved allowance.
  const [draft, setDraft] = useState<Draft | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!status) return null

  const saved = fromStatus(status)
  const form = draft ?? saved
  const dirty = draft !== null && (draft.enabled !== saved.enabled || draft.amount.trim() !== saved.amount)
  const amount = Number(form.amount)
  const amountValid = form.amount.trim() !== '' && Number.isFinite(amount) && amount > 0
  const canSave = dirty && !saving && (!form.enabled || amountValid)

  const limit = status.allowance_enabled ? status.monthly_limit_usd : null
  const share = limit ? Math.min(1, status.spent_usd / limit) : 0
  const exhausted = status.reason === 'allowance_exhausted'
  const state = exhausted ? 'Used up' : limit != null ? 'On' : 'Off'

  const edit = (patch: Partial<Draft>) => setDraft({ ...form, ...patch })

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!canSave) return
    setSaving(true)
    setError(null)
    try {
      await saveAllowance({ enabled: form.enabled, monthly_limit_usd: amountValid ? amount : null })
      setDraft(null)
    } catch (err) {
      setError(`Could not save the allowance: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className={`cost-allowance${exhausted ? ' exhausted' : ''}`} aria-labelledby="cost-allowance-title">
      <header className="cost-allowance-head">
        <h2 id="cost-allowance-title">Monthly allowance</h2>
        <span className={`cost-allowance-state ${state === 'Used up' ? 'used' : state.toLowerCase()}`}>{state}</span>
      </header>

      <div className="cost-allowance-body">
        <div className="cost-allowance-usage">
          <span className="cost-tile-label">Spent this month</span>
          <p className="cost-allowance-figure">
            <span className="cost-tile-value">{formatUsd(status.spent_usd)}</span>
            {limit != null && <span className="muted">of {formatUsd(limit)}</span>}
          </p>
          {limit != null && (
            <div
              className="cost-allowance-meter"
              role="meter"
              aria-label="Share of this month's allowance spent"
              aria-valuemin={0}
              aria-valuemax={limit}
              aria-valuenow={Math.min(status.spent_usd, limit)}
            >
              <span style={{ width: `${share * 100}%` }} />
            </div>
          )}
          <p className="muted cost-allowance-meta">
            {limit != null && !exhausted && <>${Math.max(0, limit - status.spent_usd).toFixed(2)} left · </>}
            Resets on {resetDate(status.resets_at)} (UTC)
          </p>
        </div>

        {status.editable ? (
          <form className="cost-allowance-form" onSubmit={(e) => void submit(e)}>
            <label className="cost-allowance-toggle">
              <input type="checkbox" checked={form.enabled} onChange={(e) => edit({ enabled: e.target.checked })} />
              <span>Cap LLM spend each month</span>
            </label>
            <div className="cost-allowance-row">
              <label className="cost-allowance-amount">
                <span className="cost-tile-label">Allowance</span>
                <span className="cost-allowance-input">
                  <span aria-hidden="true">$</span>
                  <input
                    type="number"
                    inputMode="decimal"
                    min="0.01"
                    step="0.01"
                    placeholder="5.00"
                    value={form.amount}
                    disabled={!form.enabled}
                    aria-invalid={form.enabled && form.amount !== '' && !amountValid}
                    onChange={(e) => edit({ amount: e.target.value })}
                  />
                  <span aria-hidden="true">/ month</span>
                </span>
              </label>
              <div className="cost-allowance-actions">
                <button type="submit" className="small" disabled={!canSave}>
                  {saving ? 'Saving…' : 'Save'}
                </button>
                {dirty && (
                  <button type="button" className="small secondary" disabled={saving} onClick={() => setDraft(null)}>
                    Discard
                  </button>
                )}
              </div>
            </div>
            <p className="muted cost-allowance-help">
              When this month&apos;s spend reaches the allowance, AI features pause until it resets. Your journal, work
              history and applications keep working.
            </p>
          </form>
        ) : (
          <p className="muted cost-allowance-help">Your allowance is managed by the administrator.</p>
        )}
      </div>

      {exhausted && (
        <p className="cost-allowance-note" role="status">
          The allowance is used up: CV generation, job scoring and journal summaries are paused
          {status.editable ? ' until it resets or you raise it.' : ' until it resets.'}
        </p>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
