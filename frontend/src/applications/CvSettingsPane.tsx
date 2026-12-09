import { useRef, useState } from 'react'
import { type CvOverrides, describeError, isInProgress, type TailoredPlacement } from '../cv/api.ts'
import { CvPipelineReport } from '../cv/CvPipelineDialog.tsx'
import { useLlm } from '../llm/store.ts'
import { type Application, applicationsApi } from './api.ts'

/** The "CV Settings" tab: how the CV was generated, with every choice (headline, summary,
 * where each role goes) editable for this application only. Each edit is saved at once; the
 * CV section of the left column regenerates the CV with them (or removes them all). */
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

  return (
    <div className={`app-cv-report${generating ? ' regenerating' : ''}`} role="tabpanel" aria-busy={generating}>
      {error && <p className="error">{error}</p>}
      {!shown ? (
        !cv && <p className="muted">No CV generated for this application yet.</p>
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
        />
      )}
    </div>
  )
}
