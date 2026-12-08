import { type FormEvent, type ReactNode, useEffect, useState } from 'react'
import { RotateCcw } from 'lucide-react'
import '../candidate-profile/candidate-profile.css'
import './cv-settings.css'
import { type CvSettings, type CvSettingsInput, type RuleKey, type TimelineRules, cvSettingsApi } from './api.ts'
import { DualSlider, Slider } from './RangeSlider.tsx'

const RULE_KEYS: RuleKey[] = ['max_entries', 'min_entries', 'high_relevance', 'irrelevant_relevance', 'min_months']

type Draft = { consent_text: string } & TimelineRules

function toDraft(s: CvSettings): Draft {
  return { consent_text: s.consent_text, ...s.rules }
}

/** A rule left at its default is sent as `null`, so it follows the default if that changes. */
function toInput(draft: Draft, defaults: TimelineRules): CvSettingsInput {
  const input = { consent_text: draft.consent_text } as CvSettingsInput
  for (const key of RULE_KEYS) input[key] = draft[key] === defaults[key] ? null : draft[key]
  return input
}

const percent = (v: number) => `${Math.round(v * 100)}%`
const roles = (n: number) => `${n} ${n === 1 ? 'role' : 'roles'}`

function months(n: number) {
  if (n === 0) return 'any length'
  const y = Math.floor(n / 12)
  const m = n % 12
  return [y && `${y} yr`, m && `${m} mo`].filter(Boolean).join(' ')
}

/** One group of settings: title, current value, a Default/Custom chip with its reset. */
function Card({
  title,
  value,
  custom,
  onReset,
  children,
}: {
  title: string
  value?: ReactNode
  custom?: boolean
  onReset?: () => void
  children: ReactNode
}) {
  return (
    <section className="cs-card">
      <header className="cs-card-head">
        <h3>{title}</h3>
        {custom !== undefined && (
          <span className={`cs-chip${custom ? ' custom' : ''}`}>{custom ? 'Custom' : 'Default'}</span>
        )}
        {custom && onReset && (
          <button type="button" className="cs-reset" onClick={onReset}>
            <RotateCcw size={13} aria-hidden="true" /> Reset
          </button>
        )}
        {value !== undefined && <output className="cs-value">{value}</output>}
      </header>
      {children}
    </section>
  )
}

export default function CvSettingsPage() {
  const [saved, setSaved] = useState<CvSettings | undefined>(undefined)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [tick, setTick] = useState(0)

  const apply = (s: CvSettings) => {
    setSaved(s)
    setDraft(toDraft(s))
  }

  useEffect(() => {
    let cancelled = false
    cvSettingsApi.get().then(
      (s) => {
        if (cancelled) return
        apply(s)
        setLoadError(null)
      },
      (e) => {
        if (!cancelled) setLoadError(`Could not load CV settings: ${String(e instanceof Error ? e.message : e)}`)
      },
    )
    return () => {
      cancelled = true
    }
  }, [tick])

  if (loadError) {
    return (
      <p className="error">
        {loadError}{' '}
        <button type="button" className="secondary small" onClick={() => setTick((t) => t + 1)}>
          Retry
        </button>
      </p>
    )
  }
  if (!saved || !draft) return <p>Loading…</p>

  const { defaults } = saved
  const dirty = JSON.stringify(draft) !== JSON.stringify(toDraft(saved))
  const update = (patch: Partial<Draft>) => setDraft({ ...draft, ...patch })
  const custom = (...keys: RuleKey[]) => keys.some((k) => draft[k] !== defaults[k])
  const reset = (...keys: RuleKey[]) => update(Object.fromEntries(keys.map((k) => [k, defaults[k]])))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setSaveError(null)
    try {
      apply(await cvSettingsApi.save(toInput(draft, defaults)))
    } catch (err) {
      setSaveError(String(err instanceof Error ? err.message : err))
    } finally {
      setSaving(false)
    }
  }

  const { min_entries: lo, max_entries: hi, irrelevant_relevance: weak, high_relevance: strong } = draft

  return (
    <form className="cs-page" onSubmit={submit}>
      <div className="cs-intro">
        <h2>Experience timeline</h2>
        <p className="cp-status">
          How generated CVs choose which roles get a full entry. The <span className="cs-default-mark inline" />{' '}
          marks on each slider show the default.
        </p>
      </div>

      <Card
        title="Roles listed in full"
        value={lo === hi ? roles(hi) : `${lo} – ${roles(hi)}`}
        custom={custom('min_entries', 'max_entries')}
        onReset={() => reset('min_entries', 'max_entries')}
      >
        <DualSlider
          min={0}
          max={20}
          step={1}
          value={[lo, hi]}
          onChange={([min_entries, max_entries]) => update({ min_entries, max_entries: Math.max(max_entries, 1) })}
          defaults={[defaults.min_entries, defaults.max_entries]}
          labels={['Minimum roles listed in full', 'Maximum roles listed in full']}
          valueText={roles}
        />
        <div className="cs-ends" aria-hidden="true">
          <span>0</span>
          <span>20</span>
        </div>
        <p className="cs-hint">
          Up to <b>{roles(hi)}</b> get a full entry; older ones are condensed into “Additional experience”.
          {lo > 0 && (
            <>
              {' '}
              If fewer than <b>{lo}</b> make it, the most relevant condensed roles are brought back.
            </>
          )}
        </p>
      </Card>

      <Card
        title="Relevance thresholds"
        value={`${percent(weak)} · ${percent(strong)}`}
        custom={custom('irrelevant_relevance', 'high_relevance')}
        onReset={() => reset('irrelevant_relevance', 'high_relevance')}
      >
        <DualSlider
          variant="zones"
          min={0}
          max={1}
          step={0.05}
          value={[weak, strong]}
          onChange={([irrelevant_relevance, high_relevance]) => update({ irrelevant_relevance, high_relevance })}
          defaults={[defaults.irrelevant_relevance, defaults.high_relevance]}
          labels={['Irrelevant threshold', 'High relevance threshold']}
          valueText={percent}
        />
        <div className="cs-ends" aria-hidden="true">
          <span>0%</span>
          <span>100%</span>
        </div>
        <ul className="cs-legend">
          <li>
            <span className="cs-swatch low" />
            <span>
              <b>Below {percent(weak)}</b> — irrelevant: always condensed, even if it leaves a gap.
            </span>
          </li>
          <li>
            <span className="cs-swatch mid" />
            <span>
              <b>
                {percent(weak)} – {percent(strong)}
              </b>{' '}
              — regular roles.
            </span>
          </li>
          <li>
            <span className="cs-swatch high" />
            <span>
              <b>{percent(strong)} and up</b> — highly relevant: may win an overlap as the shorter job.
            </span>
          </li>
        </ul>
      </Card>

      <Card
        title="Keep a trimmed role if it spans"
        value={draft.min_months === 0 ? 'Any length' : `≥ ${months(draft.min_months)}`}
        custom={custom('min_months')}
        onReset={() => reset('min_months')}
      >
        <Slider
          min={0}
          max={120}
          step={1}
          value={draft.min_months}
          onChange={(min_months) => update({ min_months })}
          defaultValue={defaults.min_months}
          label="Minimum months to keep a trimmed role"
          valueText={months}
        />
        <div className="cs-ends" aria-hidden="true">
          <span>0</span>
          <span>10 yr</span>
        </div>
        <p className="cs-hint">
          When two jobs overlap, the shorter one is trimmed rather than dropped if it still covers{' '}
          <b>{draft.min_months === 0 ? 'any time at all' : `at least ${months(draft.min_months)}`}</b>.
        </p>
      </Card>

      <Card title="Consent clause">
        <label className="cs-consent">
          <span className="cs-hint">
            Printed at the end of every generated CV.{' '}
            {draft.consent_text.trim() === '' && <b>Empty — no clause will be printed.</b>}
          </span>
          <textarea
            rows={4}
            value={draft.consent_text}
            placeholder="e.g. I hereby consent to the processing of my personal data…"
            onChange={(e) => update({ consent_text: e.target.value })}
          />
        </label>
      </Card>

      {saveError && <p className="error">{saveError}</p>}

      <div className={`cp-actions cs-actions${dirty ? ' dirty' : ''}`}>
        <button type="submit" disabled={saving || !dirty}>
          {saving ? 'Saving…' : 'Save settings'}
        </button>
        <button type="button" className="secondary" onClick={() => apply(saved)} disabled={saving || !dirty}>
          Discard changes
        </button>
        <button
          type="button"
          className="secondary"
          disabled={saving || !custom(...RULE_KEYS)}
          onClick={() => reset(...RULE_KEYS)}
        >
          Reset all to defaults
        </button>
        {dirty && <span className="cs-unsaved">Unsaved changes</span>}
      </div>
    </form>
  )
}
