import { useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  type CvOverrides,
  cvPhoto,
  cvTheme,
  describeError,
  isInProgress,
  NO_OVERRIDES,
  type TailoredPlacement,
} from '../cv/api.ts'
import { CvPipelineReport } from '../cv/CvPipelineDialog.tsx'
import { cvSettingsApi } from '../cv-settings/api.ts'
import { themePreview } from '../cv-settings/themes.ts'
import { useLlm } from '../llm/store.ts'
import { qk } from '../shell/queryClient.ts'
import { type Application, applicationsApi } from './api.ts'

/** The "CV Settings" tab: how the CV was generated, with every choice (picture, theme, headline,
 * summary, where each role goes) editable for this application only. Each edit is saved at
 * once; the CV section of the left column regenerates the CV with them (or removes them all). */
export default function CvSettingsPane({
  application,
  onChange,
}: {
  application: Application
  onChange: (application: Application) => void
}) {
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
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

  // Both requests rewrite the whole `cv_overrides` on the server, so they run one after the
  // other: sent together (moving a role saves its placement and asks for its tailoring), the
  // later one would write back the overrides from before the other and undo it.
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const inOrder = (request: () => Promise<Application>) => {
    const run = queue.current.then(async () => {
      setError(null)
      try {
        onChange(await request())
      } catch (e) {
        setError(describeError(e))
      }
    })
    queue.current = run
    return run
  }

  const save = async (next: CvOverrides) => {
    setBusy(true)
    await inOrder(() => applicationsApi.setCvOverrides(application.id, next))
    setBusy(false)
  }

  // Queues it on the worker: the role shows `queued` at once, and the page polls the
  // application until its text is there. Without the LLM the move is kept but not tailored:
  // the next CV (once AI features are back) tailors it.
  const tailor = async (roleId: number, placement: TailoredPlacement) => {
    if (llm.available) await inOrder(() => applicationsApi.tailorCvRole(application.id, roleId, placement))
  }

  // The look of the CV, at the end of the tab: the picture, then the theme.
  const themeField = (
    <>
      <PhotoField
        pending={application.cv_overrides}
        busy={busy || generating}
        onChange={(photo) => void save({ ...(application.cv_overrides ?? NO_OVERRIDES), photo })}
      />
      <ThemeField
        pending={application.cv_overrides}
        busy={busy || generating}
        onChange={(theme) => void save({ ...(application.cv_overrides ?? NO_OVERRIDES), theme })}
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
            busy: busy || generating,
            onChange: (next) => void save(next),
            tailor: (roleId, placement) => void tailor(roleId, placement),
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
  busy,
  onChange,
}: {
  pending: CvOverrides | null
  busy: boolean
  onChange: (photo: boolean | null) => void
}) {
  const id = useId()
  const settings = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) }).data
  if (!settings) return null
  const mine = pending?.photo ?? null
  const value = mine === null ? '' : mine ? 'on' : 'off'

  return (
    <div className="pl-edit pl-photo">
      <div className="pl-edit-head">
        <label className="pl-field" htmlFor={id}>
          Profile picture
        </label>
        {mine !== null && <span className="pl-edit-dot" title="Edited by you" aria-label="(edited)" />}
      </div>
      <div className="pl-theme-pick">
        <select
          id={id}
          value={value}
          disabled={busy}
          onChange={(e) => onChange(e.target.value === '' ? null : e.target.value === 'on')}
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
  busy,
  onChange,
}: {
  pending: CvOverrides | null
  busy: boolean
  onChange: (theme: string | null) => void
}) {
  const id = useId()
  // The themes and the default theme come with the CV settings (shared, cached).
  const settings = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) }).data
  if (!settings) return null
  const mine = pending?.theme || null
  const shown = cvTheme(pending, settings.theme)
  const label = (key: string) => settings.themes.find((t) => t.key === key)?.label ?? key
  const preview = themePreview(shown)

  return (
    <div className="pl-edit pl-theme">
      <div className="pl-edit-head">
        <label className="pl-field" htmlFor={id}>
          Theme
        </label>
        {mine !== null && <span className="pl-edit-dot" title="Edited by you" aria-label="(edited)" />}
      </div>
      <div className="pl-theme-row">
        {preview && <img className="pl-theme-preview" src={preview} alt="" loading="lazy" decoding="async" />}
        <div className="pl-theme-pick">
          <select id={id} value={mine ?? ''} disabled={busy} onChange={(e) => onChange(e.target.value || null)}>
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
