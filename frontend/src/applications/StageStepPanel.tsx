import { type ReactNode, useState } from 'react'
import { Check, Undo2 } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import { jobsApi, notifyJobsChanged } from '../jobs/api.ts'
import {
  type Application,
  type ApplicationStatus,
  APPLIED_STATUS,
  applicationsApi,
  INITIAL_ONLY_STATUS,
  notifyApplicationsChanged,
} from './api.ts'

type Props = {
  application: Application
  statuses: ApplicationStatus[]
  onChange: (updated: Application) => void
  /** The application was deleted (taken back from SHORTLISTED). */
  onRemoved: (id: number) => void
  onError: (message: string) => void
  /** The status pill the capsule hangs from. */
  children: ReactNode
}

/**
 * Under a SHORTLISTED or APPLIED pill, a capsule (like the interview round panel) with "advance"
 * (✓, to the state's `next_key`) and "revert" (↶: APPLIED back to SHORTLISTED, SHORTLISTED out
 * of the applications, with the job back in the Jobs inbox). Other states get the pill alone.
 * Spans with button semantics, since the capsule sits inside a list row's button.
 */
export default function StageStepPanel({ application: a, statuses, onChange, onRemoved, onError, children }: Props) {
  const [busy, setBusy] = useState(false)
  const key = a.status?.key
  if (key !== INITIAL_ONLY_STATUS && key !== APPLIED_STATUS) return <>{children}</>

  const next = statuses.find((s) => s.key === a.status?.next_key)
  const shortlisted = key === INITIAL_ONLY_STATUS

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    try {
      await action()
    } catch (e) {
      onError(`Could not change status: ${describeError(e)}`)
    } finally {
      setBusy(false)
    }
  }

  const advance = () =>
    next && run(async () => onChange(await applicationsApi.addEvent(a.id, { status: next.key })))

  const revert = () => {
    if (shortlisted) {
      if (!window.confirm('Remove from applications? Its notes and history are deleted and the job goes back to the Jobs inbox.')) return
      return run(async () => {
        await applicationsApi.remove(a.id)
        await jobsApi.clearDecision(a.job.id)
        onRemoved(a.id)
        notifyApplicationsChanged()
        notifyJobsChanged()
      })
    }
    const applied = a.events.findLast((e) => e.status.key === APPLIED_STATUS)
    return applied && run(async () => onChange(await applicationsApi.removeEvent(a.id, applied.id)))
  }

  const button = (label: string, icon: ReactNode, action: (() => unknown) | undefined) => {
    const disabled = busy || !action
    const fire = (e: React.SyntheticEvent) => {
      e.stopPropagation()
      e.preventDefault()
      if (!disabled) action!()
    }
    return (
      <span
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        aria-label={label}
        title={label}
        className="app-stage-btn"
        onClick={fire}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') fire(e)
        }}
      >
        {icon}
      </span>
    )
  }

  return (
    <span className="app-stage">
      {children}
      <span className="app-stage-panel" role="group" aria-label="Status steps">
        {button(
          next ? `Move to ${next.label}` : 'No next status',
          <Check size={14} strokeWidth={3} aria-hidden="true" />,
          next ? advance : undefined,
        )}
        {button(
          shortlisted ? 'Remove from applications' : 'Back to Shortlisted',
          <Undo2 size={14} strokeWidth={2.5} aria-hidden="true" />,
          revert,
        )}
      </span>
    </span>
  )
}
