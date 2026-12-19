import { useEffect, useRef } from 'react'
import { type CvOverrides, NO_OVERRIDES, type TailoredPlacement } from '../cv/api.ts'
import { type Application, applicationsApi } from './api.ts'

/** The requests that read or write an application's CV edits, one after the other: each edit
 * rewrites the whole `cv_overrides` on the server, so it has to start from what the one before left
 * there, and a CV is only generated once the edits made before are stored. All reject on failure. */
export function useCvEdits(application: Application, onChange: (application: Application) => void) {
  const latest = useRef(application.cv_overrides)
  useEffect(() => {
    latest.current = application.cv_overrides
  }, [application.cv_overrides])
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const unsaved = useRef(false)

  const inOrder = (request: () => Promise<Application>): Promise<void> => {
    const run = queue.current.then(async () => {
      const updated = await request()
      latest.current = updated.cv_overrides
      onChange(updated)
    })
    queue.current = run.catch(() => {})
    return run
  }

  return {
    /** Stores what `change` makes of the edits as they are by then. */
    save: (change: (current: CvOverrides) => CvOverrides) =>
      inOrder(async () => {
        unsaved.current = true
        const updated = await applicationsApi.setCvOverrides(application.id, change(latest.current ?? NO_OVERRIDES))
        unsaved.current = false
        return updated
      }),
    clear: () =>
      inOrder(async () => {
        const updated = await applicationsApi.setCvOverrides(application.id, null)
        unsaved.current = false
        return updated
      }),
    tailor: (roleId: number, placement: TailoredPlacement) =>
      inOrder(() => applicationsApi.tailorCvRole(application.id, roleId, placement)),
    /** Not right after an edit that could not be saved, which the CV would lack; asked again, it goes on. */
    generate: () =>
      inOrder(async () => {
        if (unsaved.current) {
          unsaved.current = false
          throw new Error('Your last CV edit was not saved. Save it first, or try again to go on without it.')
        }
        return applicationsApi.regenerateCv(application.id)
      }),
  }
}

export type CvEdits = ReturnType<typeof useCvEdits>
