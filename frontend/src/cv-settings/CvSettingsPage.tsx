import { type FormEvent, type ReactNode, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Check, RotateCcw } from 'lucide-react'
import '../candidate-profile/candidate-profile.css'
import './cv-settings.css'
import { type CvSettings, type CvSettingsInput, type RuleKey, type TimelineRules, cvSettingsApi } from './api.ts'
import { DualSlider, Slider } from './RangeSlider.tsx'
import { themePreview } from './themes.ts'
import ErrorState from '../mascot/ErrorState.tsx'
import LoadingState from '../shell/LoadingState.tsx'
import { qk, queryClient } from '../shell/queryClient.ts'

const RULE_KEYS: RuleKey[] = ['max_entries', 'min_entries', 'high_relevance', 'irrelevant_relevance', 'min_months']

/** The months slider's end: three years. The API accepts more, so a larger saved value is
 * brought down to it here and is written back as this on the next save. */
const MAX_MONTHS = 36

type Draft = { consent_text: string; theme: string } & TimelineRules

function toDraft(s: CvSettings): Draft {
  return {
    consent_text: s.consent_text,
    theme: s.theme,
    ...s.rules,
    min_months: Math.min(s.rules.min_months, MAX_MONTHS),
  }
}

/** The theme every CV gets unless one is picked: the first on offer. */
const defaultTheme = (s: CvSettings) => s.themes[0]?.key ?? s.theme

/** A rule (or the theme) left at its default is sent as `null`, so it follows the default if
 * that changes. */
function toInput(draft: Draft, saved: CvSettings): CvSettingsInput {
  const input = {
    consent_text: draft.consent_text,
    theme: draft.theme === defaultTheme(saved) ? null : draft.theme,
  } as CvSettingsInput
  for (const key of RULE_KEYS) input[key] = draft[key] === saved.defaults[key] ? null : draft[key]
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
  // Shown from the cache straight away and reloaded on entry.
  const query = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) })
  const saved = query.data
  const [draft, setDraft] = useState<Draft | null>(() => (saved ? toDraft(saved) : null))
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // Fresh settings (the first load, a reload in the background) replace the form's values
  // unless it holds edits of its own.
  const [base, setBase] = useState(saved)
  if (saved !== base) {
    setBase(saved)
    if (saved && (!draft || !base || JSON.stringify(draft) === JSON.stringify(toDraft(base)))) setDraft(toDraft(saved))
  }

  const apply = (s: CvSettings) => {
    setDraft(toDraft(s))
    queryClient.setQueryData(qk.cvSettings, s)
  }

  if (!saved && query.error && !query.isFetching) {
    return (
      <ErrorState errors={`Could not load CV settings: ${query.error.message}`} onRetry={() => query.refetch()} />
    )
  }
  if (!saved || !draft) return <LoadingState variant="detail" />

  const { defaults } = saved
  const firstTheme = defaultTheme(saved)
  const dirty = JSON.stringify(draft) !== JSON.stringify(toDraft(saved))
  const update = (patch: Partial<Draft>) => setDraft({ ...draft, ...patch })
  const custom = (...keys: RuleKey[]) => keys.some((k) => draft[k] !== defaults[k])
  const reset = (...keys: RuleKey[]) => update(Object.fromEntries(keys.map((k) => [k, defaults[k]])))
  const customTheme = draft.theme !== firstTheme

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setSaveError(null)
    try {
      apply(await cvSettingsApi.save(toInput(draft, saved)))
    } catch (err) {
      setSaveError(String(err instanceof Error ? err.message : err))
    } finally {
      setSaving(false)
    }
  }

  const { min_entries: lo, max_entries: hi, irrelevant_relevance: weak, high_relevance: strong } = draft

  return (
    <form className="cs-page" onSubmit={submit}>
      <Card
        title="CV theme"
        value={saved.themes.find((t) => t.key === draft.theme)?.label ?? draft.theme}
        custom={customTheme}
        onReset={() => update({ theme: firstTheme })}
      >
        <p className="cs-hint">
          How every generated CV looks. Each theme prints the same content; an application can pick another theme
          for its own CV in its <b>CV Settings</b> tab.
        </p>
        <div className="cs-themes" role="radiogroup" aria-label="CV theme">
          {saved.themes.map((theme) => {
            const preview = themePreview(theme.key)
            const checked = draft.theme === theme.key
            return (
              <label key={theme.key} className={`cs-theme${checked ? ' checked' : ''}`}>
                <input
                  type="radio"
                  className="sr-only"
                  name="cv-theme"
                  value={theme.key}
                  checked={checked}
                  onChange={() => update({ theme: theme.key })}
                />
                <span className="cs-theme-paper" aria-hidden="true">
                  {preview && <img src={preview} alt="" loading="lazy" decoding="async" />}
                  {checked && (
                    <span className="cs-theme-check">
                      <Check size={14} strokeWidth={3} />
                    </span>
                  )}
                </span>
                <span className="cs-theme-name">
                  {theme.label}
                  {theme.key === firstTheme && <span className="cs-theme-default">Default</span>}
                </span>
                <span className="cs-theme-desc">{theme.description}</span>
              </label>
            )
          })}
        </div>
      </Card>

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
          max={MAX_MONTHS}
          step={1}
          value={draft.min_months}
          onChange={(min_months) => update({ min_months })}
          defaultValue={defaults.min_months}
          label="Minimum months to keep a trimmed role"
          valueText={months}
        />
        <div className="cs-ends" aria-hidden="true">
          <span>0</span>
          <span>{months(MAX_MONTHS)}</span>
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
          disabled={saving || !(customTheme || custom(...RULE_KEYS))}
          onClick={() =>
            update({ theme: firstTheme, ...Object.fromEntries(RULE_KEYS.map((k) => [k, defaults[k]])) })
          }
        >
          Reset all to defaults
        </button>
        {dirty && <span className="cs-unsaved">Unsaved changes</span>}
      </div>
    </form>
  )
}
