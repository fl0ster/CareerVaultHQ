import { ArrowLeft, CalendarClock } from 'lucide-react'
import { type Application, formatDuration, roundLabel, serverDate } from '../applications/api.ts'
import { pageHref } from '../shell/nav.ts'
import LoadingState from '../shell/LoadingState.tsx'
import { formatWhen, interviewRounds, relativeDay } from './interviewRounds.ts'
import PrepSheet from './PrepSheet.tsx'

type Props = {
  /** The application, once loaded. */
  application: Application | null
  /** Why the application could not be loaded, if it could not. */
  error: string | null
  roundId: number
  onBack: () => void
  onChange: (updated: Application) => void
}

/** The Prepare view of an interview round (`#/interviews/<application>/<round>`), opened from
 * the round on its interview card: the round, then its prep sheet. */
export default function InterviewPrep({ application, error, roundId, onBack, onChange }: Props) {
  const back = (
    <button type="button" className="secondary small detail-back" onClick={onBack}>
      <ArrowLeft size={15} aria-hidden="true" /> Back to interviews
    </button>
  )
  if (!application) {
    return (
      <div className="detail-view">
        {back}
        {error ? <p className="detail-status">This interview does not exist (any more).</p> : <LoadingState variant="detail" />}
      </div>
    )
  }

  const { rounds } = interviewRounds(application)
  const round = rounds.find((r) => r.event.id === roundId)
  if (!round) {
    return (
      <div className="detail-view">
        {back}
        <p className="detail-status">This interview round does not exist (any more).</p>
      </div>
    )
  }

  const { event } = round
  const when = event.occurred_at ? serverDate(event.occurred_at) : null
  const duration = formatDuration(event.duration_minutes)
  const job = application.job

  return (
    <article className="detail-view iv-prep" aria-labelledby={`iv-prep-${event.id}`}>
      {back}
      <div className="detail-card iv-prep-card">
        <header className="iv-prep-head">
          <span className="iv-current-eyebrow">
            Prepare · round {round.index + 1} of {rounds.length}
          </span>
          <h2 id={`iv-prep-${event.id}`}>{roundLabel(event, round.index)}</h2>
          <p className="iv-prep-job">
            <a href={pageHref('interviews', application.id)}>{job.title ?? job.link}</a>
            {job.company && <span className="muted"> · {job.company}</span>}
          </p>
          <p className="iv-current-when">
            <CalendarClock size={14} aria-hidden="true" />
            {when ? (
              <>
                <span>{formatWhen(when)}</span>
                <span className="muted">({relativeDay(when)})</span>
              </>
            ) : (
              <span className="muted">Not scheduled</span>
            )}
            {duration && <span className="muted">· {duration}</span>}
          </p>
        </header>
        <PrepSheet key={event.id} application={application} event={event} held={round.held} onChange={onChange} />
      </div>
    </article>
  )
}
