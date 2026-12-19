import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileDown, FilePlus, FileX, RefreshCw } from 'lucide-react'
import {
  type GeneratedCv,
  cvApi,
  cvPhoto,
  cvTheme,
  describeError,
  isInProgress,
  overrideCount,
  sameOverrides,
} from '../cv/api.ts'
import { cvSettingsApi } from '../cv-settings/api.ts'
import { useLlm } from '../llm/store.ts'
import { type Application, applicationsApi } from './api.ts'
import { qk } from '../shell/queryClient.ts'

type Props = {
  application: Application
  onChange: (application: Application) => void
}

const formatCreated = (cv: GeneratedCv) =>
  new Date(cv.created_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** The CV section of the application's side column: downloads the latest CV (or generates
 * one when there is none or the last attempt failed, spinning meanwhile), generates a new one
 * (in sun yellow while edits from the CV tab, or another look, wait for it), removes those
 * edits, and lists the earlier finished CVs of the job for download. */
export default function ApplicationCv({ application, onChange }: Props) {
  const llm = useLlm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showEarlier, setShowEarlier] = useState(false)
  const cv = application.cv
  const generating = busy || (cv != null && isInProgress(cv))

  const jobId = application.job.id
  const latestId = cv?.id ?? null
  const earlierQuery = useQuery({
    queryKey: qk.cvs(jobId, latestId),
    queryFn: ({ signal }) => cvApi.list({ job_id: jobId, limit: 100 }, signal),
    select: (page) => page.items.filter((c) => c.id !== latestId && c.status === 'finished'),
  })
  // Optional extra: without it only the latest CV is offered.
  const earlier = earlierQuery.data ?? (earlierQuery.isError ? [] : undefined)

  // The theme in effect: this application's pick, else the one in CV settings (once loaded).
  const settings = useQuery({ queryKey: qk.cvSettings, queryFn: ({ signal }) => cvSettingsApi.get(signal) }).data
  const theme = settings ? cvTheme(application.cv_overrides, settings.theme) : cv?.theme
  const themeLabel = settings?.themes.find((t) => t.key === theme)?.label ?? theme
  // Edits made on the CV tab that this CV was not generated with: regenerating applies them.
  // Another look alone (theme, picture) typesets the last generated CV in it, without any LLM call.
  const textStale = cv != null && !sameOverrides(application.cv_overrides, cv.overrides)
  const themeStale = cv != null && theme !== cv.theme
  const photo = settings ? cvPhoto(application.cv_overrides, settings.photo) : cv?.photo
  const photoStale = cv != null && photo !== cv.photo
  const stale = textStale || themeStale || photoStale
  const edits = overrideCount(application.cv_overrides)

  const run = async (fn: () => Promise<Application>) => {
    setBusy(true)
    setError(null)
    try {
      onChange(await fn())
    } catch (e) {
      setError(describeError(e))
    } finally {
      setBusy(false)
    }
  }
  const generate = () => void run(() => applicationsApi.regenerateCv(application.id))
  const removeEdits = () => {
    if (
      !window.confirm(
        'Remove all your edits to the CV (picture, theme, headline, summary, roles)? The next CV is generated from scratch.',
      )
    )
      return
    void run(() => applicationsApi.setCvOverrides(application.id, null))
  }

  let main
  if (generating) {
    main = (
      <span className="app-cv-main generating" role="status" title="Generating the CV…">
        <span className="spinner" aria-hidden="true" />
        <span className="app-cv-text">Generating…</span>
      </span>
    )
  } else if (cv?.status === 'finished') {
    main = (
      <a className="app-cv-main ready" href={cvApi.pdfUrl(cv.id)} download title="Download the latest CV (PDF)">
        <FileDown size={16} aria-hidden="true" />
        <span className="app-cv-text">Download CV</span>
      </a>
    )
  } else {
    const failed = cv?.status === 'failed'
    main = (
      <button
        type="button"
        className={`app-cv-main${failed ? ' failed' : ''}`}
        onClick={generate}
        disabled={!llm.available}
        title={
          llm.message ??
          (failed ? `CV generation failed${cv?.error ? `: ${cv.error}` : ''}. Click to try again.` : 'Generate a CV for this job')
        }
      >
        {failed ? <FileX size={16} aria-hidden="true" /> : <FilePlus size={16} aria-hidden="true" />}
        <span className="app-cv-text">{failed ? 'Retry CV' : 'Generate CV'}</span>
      </button>
    )
  }

  return (
    <section className="app-section app-cv" aria-labelledby={`app-cv-${application.id}`}>
      <h3 id={`app-cv-${application.id}`}>CV</h3>
      <div className="app-cv-control">
        {main}
        {cv?.status === 'finished' && !generating && (
          <button
            type="button"
            className={`app-cv-info${stale ? ' stale' : ''}`}
            onClick={generate}
            disabled={!llm.available}
            title={
              llm.message ??
              (textStale
                ? 'Your CV edits are not in this CV yet: apply them to the last generated CV'
                : themeStale
                  ? `This CV is not in the ${themeLabel} theme yet: typeset the last generated CV in it (no AI calls)`
                  : photoStale
                    ? `${photo ? 'Add' : 'Remove'} your picture: typeset the last generated CV again (no AI calls)`
                    : edits > 0
                    ? 'Apply your edits to the last generated CV again (remove the edits to generate from scratch)'
                    : 'Generate a new CV')
            }
            aria-label={
              textStale || edits > 0
                ? 'Apply your CV edits'
                : themeStale
                  ? `Use the ${themeLabel} theme`
                  : photoStale
                    ? `${photo ? 'Add' : 'Remove'} your picture`
                    : 'Generate a new CV'
            }
          >
            <RefreshCw size={14} aria-hidden="true" />
          </button>
        )}
      </div>
      {edits > 0 && !generating && (
        <button type="button" className="app-cv-toggle" onClick={removeEdits} disabled={busy}>
          Remove CV edits ({edits})
        </button>
      )}
      {earlier && earlier.length > 0 && (
        <div className="app-cv-earlier">
          <button
            type="button"
            className="app-cv-toggle"
            aria-expanded={showEarlier}
            onClick={() => setShowEarlier((v) => !v)}
          >
            {showEarlier ? 'Hide earlier versions' : `Earlier versions (${earlier.length})`}
          </button>
          {showEarlier && (
            <ul>
              {earlier.map((c) => (
                <li key={c.id}>
                  <a href={cvApi.pdfUrl(c.id)} download title={`Download CV #${c.id} (PDF)`}>
                    <FileDown size={13} aria-hidden="true" /> {formatCreated(c)}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {error && <p className="error app-cv-error">{error}</p>}
    </section>
  )
}
