import { type ReactNode, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { describeError } from '../cv/api.ts'
import Calendar from '../shell/Calendar.tsx'
import { noteOfferAccepted } from '../support/store.ts'
import { type Application, applicationsApi } from './api.ts'

/** "Title at Company", or empty without either. */
const jobLine = (application: Application) =>
  [application.job.title, application.job.company].filter(Boolean).join(' at ')

/** Accepts the offer; the first acceptance ever also asks for support ("Buy me a coffee"). */
async function acceptOffer(application: Application, startDate: string): Promise<Application> {
  const accepted = await applicationsApi.accept(application.id, startDate)
  void noteOfferAccepted()
  return accepted
}

/** A modal form answering an offer. Rendered in `document.body`, so it can be opened from
 * inside a list row's button. */
function OfferDialog({
  title,
  application,
  className,
  onSubmit,
  onClose,
  children,
}: {
  title: string
  /** Names its job under the title. */
  application?: Application
  className?: string
  onSubmit: (event: React.FormEvent) => void
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  const job = application && jobLine(application)

  // React events bubble through the portal to the opener; keep them from reaching a row.
  return createPortal(
    <dialog
      ref={ref}
      className={`accept-dialog${className ? ` ${className}` : ''}`}
      onClose={onClose}
      onClick={(e) => {
        e.stopPropagation()
        if (e.target === ref.current) onClose()
      }}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <form onSubmit={onSubmit}>
        <h2>{title}</h2>
        {job && <p className="muted accept-dialog-job">{job}</p>}
        {children}
      </form>
    </dialog>,
    document.body,
  )
}

/** Runs `action`, keeping `busy` / `error` for a dialog's submit. */
function useSubmit() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (e) {
      setError(describeError(e))
      setBusy(false)
    }
  }
  return { busy, error, run }
}

type DialogProps = {
  application: Application
  onAccepted: (application: Application) => void
  onClose: () => void
}

/** Asks for the start date of the offered position, then accepts the offer. */
export function AcceptOfferDialog({ application, onAccepted, onClose }: DialogProps) {
  const [startDate, setStartDate] = useState(application.start_date ?? '')
  const { busy, error, run } = useSubmit()

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    if (!startDate) return
    void run(async () => onAccepted(await acceptOffer(application, startDate)))
  }

  return (
    <OfferDialog title="Select start date" className="start-date-dialog" onSubmit={submit} onClose={onClose}>
      <Calendar menus value={startDate} onPick={setStartDate} />
      {error && <p className="error">{error}</p>}
      <div className="accept-dialog-buttons">
        <button type="button" className="secondary small" onClick={onClose} disabled={busy}>
          Cancel
        </button>
        <button type="submit" className="small accept-dialog-submit" disabled={busy || !startDate}>
          {busy ? 'Accepting…' : 'Confirm'}
        </button>
      </div>
    </OfferDialog>
  )
}

/** Confirms declining the offer, with an optional reason (the note of the `DECLINED` state). */
export function DeclineOfferDialog({
  application,
  onDeclined,
  onClose,
}: {
  application: Application
  onDeclined: (application: Application) => void
  onClose: () => void
}) {
  const [note, setNote] = useState('')
  const { busy, error, run } = useSubmit()

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    void run(async () => onDeclined(await applicationsApi.decline(application.id, note.trim())))
  }

  return (
    <OfferDialog title="Decline the offer" application={application} onSubmit={submit} onClose={onClose}>
      <label className="accept-dialog-field">
        <span>Reason (optional)</span>
        <textarea
          autoFocus
          rows={3}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="e.g. salary, location, a better offer elsewhere"
        />
      </label>
      <p className="muted accept-dialog-hint">
        The application is closed as declined. Remove the “Declined” state later to reopen the offer.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="accept-dialog-buttons">
        <button type="button" className="secondary small" onClick={onClose} disabled={busy}>
          Cancel
        </button>
        <button type="submit" className="small decline-dialog-submit" disabled={busy}>
          {busy ? 'Declining…' : 'Decline offer'}
        </button>
      </div>
    </OfferDialog>
  )
}

/** A `role="button"` span (not a `<button>`) so it can sit inside a list row's button, like
 * the status pills. */
function PillButton({
  className,
  title,
  onActivate,
  children,
}: {
  className: string
  title: string
  onActivate: () => void
  children: ReactNode
}) {
  const activate = (e: React.SyntheticEvent) => {
    e.stopPropagation()
    e.preventDefault()
    onActivate()
  }
  return (
    <span
      role="button"
      tabIndex={0}
      className={className}
      onClick={activate}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') activate(e)
      }}
      title={title}
    >
      {children}
    </span>
  )
}

/** Accepts the application's offer after asking for its start date (the known one is filled in). */
export function AcceptOfferButton({
  application,
  onAccepted,
}: {
  application: Application
  onAccepted: (application: Application) => void
}) {
  const [asking, setAsking] = useState(false)

  return (
    <>
      <PillButton
        className="accept-offer"
        onActivate={() => setAsking(true)}
        title="Accept the offer and add the position to My Career"
      >
        <span aria-hidden="true">✓</span> Accept
      </PillButton>
      {asking && (
        <AcceptOfferDialog
          application={application}
          onAccepted={(updated) => {
            setAsking(false)
            onAccepted(updated)
          }}
          onClose={() => setAsking(false)}
        />
      )}
    </>
  )
}

/** Declines the application's offer after confirming it (and asking for an optional reason). */
export function DeclineOfferButton({
  application,
  onDeclined,
}: {
  application: Application
  onDeclined: (application: Application) => void
}) {
  const [asking, setAsking] = useState(false)

  return (
    <>
      <PillButton
        className="decline-offer"
        onActivate={() => setAsking(true)}
        title="Decline the offer (closes the application)"
      >
        <span aria-hidden="true">✕</span> Decline
      </PillButton>
      {asking && (
        <DeclineOfferDialog
          application={application}
          onDeclined={(updated) => {
            setAsking(false)
            onDeclined(updated)
          }}
          onClose={() => setAsking(false)}
        />
      )}
    </>
  )
}
