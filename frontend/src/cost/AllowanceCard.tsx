import { useState } from 'react'
import type { LlmStatus } from '../llm/api.ts'
import { saveAllowance, useLlmStatus } from '../llm/store.ts'
import { formatUsd } from './format.ts'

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
      <div className="cost-allowance-head">
        <h2 id="cost-allowance-title">Monthly allowance</h2>
        <span className="muted">Resets on {resetDate(status.resets_at)} (UTC)</span>
      </div>

      <p className="cost-allowance-spend">
        <span className="cost-tile-value small">{formatUsd(status.spent_usd)}</span>{' '}
        {limit != null ? <>of {formatUsd(limit)} spent this month</> : <>spent this month, no cap</>}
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
      {exhausted && (
        <p className="cost-allowance-note">
          The allowance is used up: AI features (CV generation, job scoring, journal summaries) are paused
          {status.editable ? ' until it resets or you raise it.' : ' until it resets.'} Everything else works as usual.
        </p>
      )}

      {status.editable ? (
        <form className="cost-allowance-form" onSubmit={(e) => void submit(e)}>
          <label className="cost-allowance-toggle">
            <input type="checkbox" checked={form.enabled} onChange={(e) => edit({ enabled: e.target.checked })} />
            <span>Cap LLM spend per month</span>
          </label>
          <label className="cost-allowance-amount">
            <span>Allowance (USD)</span>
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
          </label>
          <div className="cost-allowance-actions">
            <button type="submit" className="small" disabled={!canSave}>
              {saving ? 'Saving…' : 'Save'}
            </button>
            <button type="button" className="small secondary" disabled={saving || !dirty} onClick={() => setDraft(null)}>
              Discard
            </button>
          </div>
        </form>
      ) : (
        <p className="muted">Your allowance is managed by the administrator.</p>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
