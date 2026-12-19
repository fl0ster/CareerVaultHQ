import { useState } from 'react'
import { describeError } from '../cv/api.ts'
import {
  type Application,
  type ApplicationStatus,
  applicationsApi,
  fromWhen,
  roundLabel,
} from '../applications/api.ts'
import ApplicationStatusControl from '../applications/ApplicationStatusControl.tsx'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import { CardOpenButton } from '../shell/OpenChevron.tsx'
import { openOnClick } from '../shell/openOnClick.ts'
import SaveSlide, { SaveAnnouncement } from '../shell/SaveSlide.tsx'
import { useSaveState } from '../shell/useSaveState.ts'
import InterviewStepper from './InterviewStepper.tsx'
import PrepareLink from './PrepareLink.tsx'
import { PREP_NOTES_PLACEHOLDER, type Round, interviewRounds } from './interviewRounds.ts'

type Props = {
  application: Application
  statuses: ApplicationStatus[]
  onOpen: (id: number) => void
  onOpenCompany: (id: string) => void
  onChange: (updated: Application) => void
}

/** An application in the interview stage: the round it is at, its notes, and the way through
 * the rounds to the offer. */
export default function InterviewCard({ application: a, statuses, onOpen, onOpenCompany, onChange }: Props) {
  const { rounds, current } = interviewRounds(a)
  // Requests in flight (a note save can still be running when Mark held is clicked).
  const [inFlight, setInFlight] = useState(0)
  const busy = inFlight > 0
  const [error, setError] = useState<string | null>(null)

  const run = async (fn: () => Promise<Application>) => {
    setInFlight((n) => n + 1)
    setError(null)
    try {
      onChange(await fn())
    } catch (e) {
      setError(describeError(e))
    } finally {
      setInFlight((n) => n - 1)
    }
  }

  return (
    <article className="iv-card clickable-card" onClick={openOnClick(() => onOpen(a.id))}>
      <header className="iv-card-head">
        <div className="iv-card-title">
          <button type="button" className="iv-card-job item-title" onClick={() => onOpen(a.id)}>
            {a.job.title ?? a.job.link}
          </button>
          <div className="iv-card-meta">
            {a.job.company && (
              <CompanyTagBadge
                companyId={a.job.company_id}
                tag={a.job.company_tag}
                name={a.job.company}
                onOpenCompany={onOpenCompany}
              />
            )}
          </div>
        </div>
        <div className="iv-card-head-actions">
          <ApplicationStatusControl application={a} statuses={statuses} onChange={onChange} onError={setError} />
          <CardOpenButton label="Open application" onOpen={() => onOpen(a.id)} />
        </div>
      </header>

      <div className="iv-card-body">
        <div className="iv-card-side">
          {rounds.length > 0 && (
            <div className="iv-stepper-wrap">
              <InterviewStepper
                application={a}
                rounds={rounds}
                current={current}
                onSchedule={(eventId, when, track) =>
                  void run(() => track(applicationsApi.updateEvent(a.id, eventId, { occurred_at: fromWhen(when) })))
                }
              />
            </div>
          )}
        </div>
        {current ? (
          <CurrentStep
            key={current.event.id}
            application={a}
            round={current}
            total={rounds.length}
            busy={busy}
            onSaveNote={(note, track) =>
              void run(() => track(applicationsApi.updateEvent(a.id, current.event.id, { note })))
            }
          />
        ) : (
          <p className="iv-current muted">No interview round to show.</p>
        )}
      </div>

      {error && <p className="error">{error}</p>}
    </article>
  )
}

function CurrentStep({
  application,
  round,
  total,
  busy,
  onSaveNote,
}: {
  application: Application
  round: Round
  total: number
  busy: boolean
  /** `track` follows the request, for the round's name to show it. */
  onSaveNote: (note: string, track: ReturnType<typeof useSaveState>['track']) => void
}) {
  const { event } = round
  const [note, setNote] = useState(event.note)
  const { state, track } = useSaveState()
  const kind = event.title || null
  const sheet = event.prep_sheet

  const saveNote = () => {
    if (note === event.note) return
    onSaveNote(note, track)
  }

  return (
    <section className={`iv-current${round.held ? ' held' : ''}`} aria-label="Current interview step" data-no-open>
      <header className="iv-current-header">
        <div className="iv-current-head">
          <span className="iv-current-eyebrow">
            {round.held ? 'Last round' : 'Next round'} · {round.index + 1} of {total}
          </span>
          <SaveSlide state={state} className="iv-current-name">
            {kind ?? roundLabel(event, round.index)}
          </SaveSlide>
          <SaveAnnouncement state={state} />
        </div>
        {(!round.held || sheet?.text) && (
          <PrepareLink
            applicationId={application.id}
            eventId={event.id}
            sheet={sheet}
            label={`round ${round.index + 1}`}
          />
        )}
      </header>
      <label className="iv-current-notes">
        <span className="sr-only">Notes for round {round.index + 1} at {application.job.company ?? 'this company'}</span>
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          onBlur={saveNote}
          placeholder={round.held ? 'How did it go?' : PREP_NOTES_PLACEHOLDER}
          rows={6}
          disabled={busy}
        />
      </label>
    </section>
  )
}
