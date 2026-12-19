import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  type CvOverrides,
  cvPhoto,
  cvTheme,
  describeError,
  isInProgress,
  type TailoredPlacement,
} from '../cv/api.ts'
import { CvPipelineReport, type ReportEditing } from '../cv/CvPipelineDialog.tsx'
import FieldHead from '../cv/FieldHead.tsx'
import { cvSettingsApi } from '../cv-settings/api.ts'
import { themePreview } from '../cv-settings/themes.ts'
import { useLlm } from '../llm/store.ts'
import { qk } from '../shell/queryClient.ts'
import { useSaveState } from '../shell/useSaveState.ts'
import type { Application } from './api.ts'
import type { CvEdits } from './useCvEdits.ts'

/** The "CV" tab: how the CV was generated, with every choice (picture, theme, headline,
 * summary, where each role goes) editable for this application only. Each edit is saved at
 * once; the CV section of the side column regenerates the CV with them (or removes them all). */
export default function CvSettingsPane({
  application,
  edits,
}: {
  application: Application
  edits: CvEdits
}) {
  const llm = useLlm()
  const [error, setError] = useState<string | null>(null)
  const cv = application.cv
  const generating = cv != null && isInProgress(cv)
  // While a CV is generated the report stays, dimmed and locked: for the user's edits applied
  // to a base it is that base's report already; otherwise it is the last CV's until the new
  // one is done.
  const showable = cv != null && (!generating || cv.base != null)
  const [last, setLast] = useState(showable ? cv : null)
  if (showable && last !== cv) setLast(cv)
  const shown = showable ? cv : last

  const save: ReportEditing['onChange'] = (change) => {
    setError(null)
    return edits.save(change)
  }
  const onError = (e: unknown) => setError(describeError(e))

  // Queues it on the worker: the role shows `queued` at once, and the page polls the
  // application until its text is there. Without the LLM the move is kept but not tailored:
  // the next CV (once AI features are back) tailors it.
  const tailor = (roleId: number, placement: TailoredPlacement) => {
    if (llm.available) edits.tailor(roleId, placement).catch(onError)
  }

  // The look of the CV, at the end of the tab: the picture, then the theme.
  const themeField = (
    <>
      <PhotoField
        pending={application.cv_overrides}
        locked={generating}
        onChange={(photo) => save((current) => ({ ...current, photo }))}
        onError={onError}
      />
      <ThemeField
        pending={application.cv_overrides}
        locked={generating}
        onChange={(theme) => save((current) => ({ ...current, theme }))}
        onError={onError}
      />
    </>
  )

  return (
    <div className={`app-cv-report${generating ? ' regenerating' : ''}`} role="tabpanel" aria-busy={generating}>
      {error && <p className="error">{error}</p>}
      {!shown ? (
        <>
          {!cv && <p className="muted">No CV generated for this application yet.</p>}
          {themeField}
        </>
      ) : (
        <CvPipelineReport
          // Kept mounted (folds as they are) across CVs built on the same base.
          key={shown.base?.id ?? shown.id}
          cv={shown}
          editing={{
            pending: application.cv_overrides,
            locked: generating,
            onChange: save,
            onError,
            tailor,
          }}
          beforeMore={themeField}
        />
      )}
    </div>
  )
}

/** Whether this application's CV prints the profile picture: as in CV settings, or set for
 * this CV alone. */
function PhotoField({
  pending,
  locked,
  onChange,
  onError,
}: {
  pending: CvOverrides | null
  locked: boolean
  onChange: (photo: boolean | null) => Promise<unknown>
  onError: (error: unknown) => void
}) {
  const id = useId()
  const { state, track } = useSaveState()
  const settings = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) }).data
  if (!settings) return null
  const mine = pending?.photo ?? null
  const save = (photo: boolean | null) => void track(onChange(photo)).catch(onError)
  const value = mine === null ? '' : mine ? 'on' : 'off'

  return (
    <div className="pl-edit pl-photo">
      <FieldHead
        label="Profile picture"
        htmlFor={id}
        state={state}
        revert={{
          edited: mine !== null,
          onRevert: () => save(null),
          label: 'Set for this CV alone. Revert to CV settings',
          disabled: locked,
        }}
      />
      <div className="pl-theme-pick">
        <select
          id={id}
          value={value}
          disabled={locked}
          onChange={(e) => save(e.target.value === '' ? null : e.target.value === 'on')}
        >
          <option value="">As in CV settings ({settings.photo ? 'shown' : 'not shown'})</option>
          <option value="on">Shown in the header</option>
          <option value="off">Not shown</option>
        </select>
        <span className="muted">
          {cvPhoto(pending, settings.photo)
            ? 'Your picture from personal details, beside your name.'
            : 'The CV has no picture.'}
        </span>
      </div>
    </div>
  )
}

/** The theme this application's CV is typeset in: the one in CV settings, or one picked for
 * this CV alone. */
function ThemeField({
  pending,
  locked,
  onChange,
  onError,
}: {
  pending: CvOverrides | null
  locked: boolean
  onChange: (theme: string | null) => Promise<unknown>
  onError: (error: unknown) => void
}) {
  const id = useId()
  const { state, track } = useSaveState()
  // The themes and the default theme come with the CV settings (shared, cached).
  const settings = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) }).data
  if (!settings) return null
  const mine = pending?.theme || null
  const save = (theme: string | null) => void track(onChange(theme)).catch(onError)
  const shown = cvTheme(pending, settings.theme)
  const label = (key: string) => settings.themes.find((t) => t.key === key)?.label ?? key
  const preview = themePreview(shown)

  return (
    <div className="pl-edit pl-theme">
      <FieldHead
        label="Theme"
        htmlFor={id}
        state={state}
        revert={{
          edited: mine !== null,
          onRevert: () => save(null),
          label: 'Set for this CV alone. Revert to CV settings',
          disabled: locked,
        }}
      />
      <div className="pl-theme-row">
        {preview && <img className="pl-theme-preview" src={preview} alt="" loading="lazy" decoding="async" />}
        <div className="pl-theme-pick">
          <select
            id={id}
            value={mine ?? ''}
            disabled={locked}
            onChange={(e) => save(e.target.value || null)}
          >
            <option value="">As in CV settings ({label(settings.theme)})</option>
            {settings.themes.map((t) => (
              <option key={t.key} value={t.key}>
                {t.label}
              </option>
            ))}
          </select>
          <span className="muted">{settings.themes.find((t) => t.key === shown)?.description}</span>
        </div>
      </div>
    </div>
  )
}
