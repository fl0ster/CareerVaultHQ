import { type ReactNode, useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Check, RotateCcw } from 'lucide-react'
import '../candidate-profile/candidate-profile.css'
import './cv-settings.css'
import { type CvSettings, type CvSettingsInput, type RuleKey, type TimelineRules, cvSettingsApi } from './api.ts'
import { DualSlider, Slider } from './RangeSlider.tsx'
import { themePreview } from './themes.ts'
import { savePhoto } from '../candidate-profile/details.ts'
import PhotoPicker from '../candidate-profile/PhotoPicker.tsx'
import { useCandidateDetails } from '../candidate-profile/store.ts'
import ErrorState from '../mascot/ErrorState.tsx'
import LoadingState from '../shell/LoadingState.tsx'
import { qk, queryClient } from '../shell/queryClient.ts'

const RULE_KEYS: RuleKey[] = ['max_entries', 'min_entries', 'high_relevance', 'irrelevant_relevance', 'min_months']

/** The months slider's end: three years. The API accepts more, so a larger saved value is
 * brought down to it here and is written back as this on the next save. */
const MAX_MONTHS = 36

/** How long a slider rests before its value is saved (it changes on every step of a drag). */
const SLIDER_SAVE_DELAY_MS = 600

/** How long "Saved" stays next to a card's title. */
const SAVED_SHOWN_MS = 2000

type Draft = { consent_text: string; theme: string; trim_overlaps: boolean; photo: boolean } & TimelineRules

/** The cards that save on their own, each showing how its last save went. */
type CardId = 'theme' | 'photo' | 'roles' | 'thresholds' | 'overlaps' | 'months' | 'consent'
type SaveState = { card: CardId; state: 'saving' | 'saved' | 'error'; message?: string }

function toDraft(s: CvSettings): Draft {
  return {
    consent_text: s.consent_text,
    theme: s.theme,
    trim_overlaps: s.trim_overlaps,
    photo: s.photo,
    ...s.rules,
    min_months: Math.min(s.rules.min_months, MAX_MONTHS),
  }
}

/** A rule left at its default is sent as `null`, so it follows the default if that changes. */
function toInput(draft: Draft, defaults: TimelineRules): CvSettingsInput {
  const input = {
    consent_text: draft.consent_text,
    theme: draft.theme,
    trim_overlaps: draft.trim_overlaps,
    photo: draft.photo,
  } as CvSettingsInput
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

/** How the card's last save went: saving, saved (for a moment) or why it failed. */
function SaveStatus({ save }: { save: SaveState | undefined }) {
  if (!save) return null
  if (save.state === 'saving') return <span className="cs-status">Saving…</span>
  if (save.state === 'saved') {
    return (
      <span className="cs-status saved">
        <Check size={13} aria-hidden="true" /> Saved
      </span>
    )
  }
  return <span className="cs-status error">Not saved: {save.message}</span>
}

/** One group of settings: title, how its last save went, current value, and for rules a
 * Default/Custom chip with its reset. */
function Card({
  title,
  value,
  custom,
  onReset,
  save,
  children,
}: {
  title: string
  value?: ReactNode
  custom?: boolean
  onReset?: () => void
  save?: SaveState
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
        <span role="status" className="cs-status-slot">
          <SaveStatus save={save} />
        </span>
        {value !== undefined && <output className="cs-value">{value}</output>}
      </header>
      {children}
    </section>
  )
}

/** Every change is saved on its own: the theme, the picture and a reset at once, a slider once it rests,
 * the consent clause with its own button. */
export default function CvSettingsPage() {
  // Shown from the cache straight away and reloaded on entry.
  const query = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) })
  const saved = query.data
  // The profile picture (`''`: none; `undefined` while the details load).
  const details = useCandidateDetails().data
  const picture = details === undefined ? undefined : (details?.photo ?? '')
  const [draft, setDraft] = useState<Draft | null>(() => (saved ? toDraft(saved) : null))
  const [consent, setConsent] = useState<string | null>(() => saved?.consent_text ?? null)
  const [save, setSave] = useState<SaveState | null>(null)
  // A change of the user's is still waiting to be saved, or being saved.
  const [waiting, setWaiting] = useState(false)

  // What the settings should be once every save is through: each save sends all of it (the
  // API replaces the whole row), one save at a time, so the last change always wins. Only
  // the event handlers below touch these.
  const wanted = useRef<{ draft: Draft; defaults: TimelineRules } | null>(null)
  const timer = useRef<number | null>(null)
  const pendingCard = useRef<CardId | null>(null)
  const chain = useRef<Promise<void>>(Promise.resolve())
  const savedTimer = useRef<number | null>(null)

  // Fresh settings (the first load, a reload in the background) replace the values shown
  // unless a change of the user's is still on its way.
  const [base, setBase] = useState(saved)
  if (saved !== base) {
    setBase(saved)
    if (saved && !waiting) {
      setDraft(toDraft(saved))
      if (consent === null || consent === base?.consent_text) setConsent(saved.consent_text)
    }
  }

  const flush = (card: CardId) => {
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = null
    chain.current = chain.current.then(async () => {
      const sent = wanted.current
      if (!sent) return
      try {
        const result = await cvSettingsApi.save(toInput(sent.draft, sent.defaults))
        if (wanted.current !== sent) return // a later change is on its way: it reports
        queryClient.setQueryData(qk.cvSettings, result)
        setWaiting(false)
        setSave({ card, state: 'saved' })
        if (savedTimer.current !== null) window.clearTimeout(savedTimer.current)
        savedTimer.current = window.setTimeout(() => setSave((s) => (s?.state === 'saved' ? null : s)), SAVED_SHOWN_MS)
      } catch (err) {
        if (wanted.current !== sent) return
        setWaiting(false)
        setSave({ card, state: 'error', message: String(err instanceof Error ? err.message : err) })
      }
    })
  }

  // Leaving the page with a slider's value still waiting to be saved saves it then.
  useEffect(
    () => () => {
      if (timer.current !== null && pendingCard.current) flush(pendingCard.current)
    },
    [],
  )

  if (!saved && query.error && !query.isFetching) {
    return (
      <ErrorState errors={`Could not load CV settings: ${query.error.message}`} onRetry={() => query.refetch()} />
    )
  }
  if (!saved || !draft || consent === null) return <LoadingState variant="detail" />

  const { defaults } = saved

  /** Apply `patch` and save it from `card`: after `delay` ms of rest, or at once. */
  const change = (card: CardId, patch: Partial<Draft>, delay = 0) => {
    const next = { ...(wanted.current?.draft ?? draft), ...patch }
    wanted.current = { draft: next, defaults }
    setDraft(next)
    setWaiting(true)
    setSave({ card, state: 'saving' })
    if (timer.current !== null) window.clearTimeout(timer.current)
    pendingCard.current = card
    if (delay > 0) timer.current = window.setTimeout(() => flush(card), delay)
    else flush(card)
  }
  const slide = (card: CardId, patch: Partial<Draft>) => change(card, patch, SLIDER_SAVE_DELAY_MS)
  const custom = (...keys: RuleKey[]) => keys.some((k) => draft[k] !== defaults[k])
  const reset = (card: CardId, ...keys: RuleKey[]) =>
    change(card, Object.fromEntries(keys.map((k) => [k, defaults[k]])))
  const statusOf = (card: CardId) => (save?.card === card ? save : undefined)

  const consentChanged = consent.trim() !== draft.consent_text.trim()
  const { min_entries: lo, max_entries: hi, irrelevant_relevance: weak, high_relevance: strong } = draft

  return (
    <div className="cs-page">
      <Card title="CV theme" save={statusOf('theme')}>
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
                  onChange={() => change('theme', { theme: theme.key })}
                />
                <span className="cs-theme-paper" aria-hidden="true">
                  {preview && <img src={preview} alt="" loading="lazy" decoding="async" />}
                  {checked && (
                    <span className="cs-theme-check">
                      <Check size={14} strokeWidth={3} />
                    </span>
                  )}
                </span>
                <span className="cs-theme-name">{theme.label}</span>
                <span className="cs-theme-desc">{theme.description}</span>
              </label>
            )
          })}
        </div>
      </Card>

      <Card title="Profile picture" save={statusOf('photo')}>
        <div className="cs-photo-row">
          {picture !== undefined && <PhotoPicker photo={picture} onChange={savePhoto} size={64} compact />}
          <label className="cs-photo">
            <input type="checkbox" checked={draft.photo} onChange={(e) => change('photo', { photo: e.target.checked })} />
            <span className="cs-photo-text">
              <span className="cs-photo-label">Show photo in CV</span>
              <span className="cs-photo-sub">
                Not recommended: most companies prefer CVs without a photo. Each application’s CV can override this.
              </span>
            </span>
          </label>
        </div>
      </Card>

      <Card
        title="Roles listed in full"
        value={lo === hi ? roles(hi) : `${lo} – ${roles(hi)}`}
        custom={custom('min_entries', 'max_entries')}
        onReset={() => reset('roles', 'min_entries', 'max_entries')}
        save={statusOf('roles')}
      >
        <DualSlider
          min={0}
          max={20}
          step={1}
          value={[lo, hi]}
          onChange={([min_entries, max_entries]) =>
            slide('roles', { min_entries, max_entries: Math.max(max_entries, 1) })
          }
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
        onReset={() => reset('thresholds', 'irrelevant_relevance', 'high_relevance')}
        save={statusOf('thresholds')}
      >
        <DualSlider
          variant="zones"
          min={0}
          max={1}
          step={0.05}
          value={[weak, strong]}
          onChange={([irrelevant_relevance, high_relevance]) =>
            slide('thresholds', { irrelevant_relevance, high_relevance })
          }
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

      <Card title="Overlapping roles" save={statusOf('overlaps')}>
        <label className="cs-toggle">
          <input
            type="checkbox"
            checked={draft.trim_overlaps}
            onChange={(e) => change('overlaps', { trim_overlaps: e.target.checked })}
          />
          <span>Trim overlapping roles</span>
        </label>
        <p className="cs-hint">
          {draft.trim_overlaps
            ? 'When two jobs overlap, one is trimmed or dropped, so the CV never shows parallel employment.'
            : 'Every role keeps its own dates and nothing is dropped: overlapping jobs are listed side by side.'}
        </p>
      </Card>

      {draft.trim_overlaps && (
        <Card
          title="Keep a trimmed role if it spans"
          value={draft.min_months === 0 ? 'Any length' : `≥ ${months(draft.min_months)}`}
          custom={custom('min_months')}
          onReset={() => reset('months', 'min_months')}
          save={statusOf('months')}
        >
          <Slider
            min={0}
            max={MAX_MONTHS}
            step={1}
            value={draft.min_months}
            onChange={(min_months) => slide('months', { min_months })}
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
      )}

      <Card title="Consent clause" save={statusOf('consent')}>
        <form
          className="cs-consent"
          onSubmit={(e) => {
            e.preventDefault()
            if (consentChanged) change('consent', { consent_text: consent.trim() })
          }}
        >
          <label className="cs-consent">
            <span className="cs-hint">
              Printed at the end of every generated CV.{' '}
              {consent.trim() === '' && <b>Empty — no clause will be printed.</b>}
            </span>
            <textarea
              rows={4}
              value={consent}
              placeholder="e.g. I hereby consent to the processing of my personal data…"
              onChange={(e) => setConsent(e.target.value)}
            />
          </label>
          <div className="cs-consent-actions">
            <button type="submit" className="small" disabled={!consentChanged}>
              Save clause
            </button>
            {consentChanged && <span className="cs-unsaved">Unsaved changes</span>}
          </div>
        </form>
      </Card>
    </div>
  )
}
