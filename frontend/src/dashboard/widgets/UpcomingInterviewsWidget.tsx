import '../../interviews/interviews.css'
import { ChevronRight } from 'lucide-react'
import { serverDate } from '../../applications/api.ts'
import PrepareLink from '../../interviews/PrepareLink.tsx'
import { formatShortDay, formatWhen, relativeDay } from '../../interviews/interviewRounds.ts'
import { pageHref } from '../../shell/nav.ts'
import '../../shell/clickable.css'
import type { UpcomingRound } from '../api.ts'

const company = (r: UpcomingRound) => r.company ?? r.job_title ?? 'Unknown company'
const kind = (r: UpcomingRound) => r.title || `Round ${r.round}`

/** The next scheduled interview round, large, with the way to its prep sheet; the ones after it
 * as rows. Only shown while something is scheduled. */
export default function UpcomingInterviewsWidget({ rounds }: { rounds: UpcomingRound[] }) {
  const [next, ...later] = rounds
  const when = serverDate(next.scheduled_at)
  const day = relativeDay(when)
  return (
    <section className="dash-card next-round" aria-labelledby="dash-next-round">
      <header className="dash-head">
        <h3 id="dash-next-round">Next interview</h3>
      </header>
      <div className={`next-round-main${day === 'today' || day === 'tomorrow' ? ' soon' : ''}`}>
        <p className="next-round-day">{day}</p>
        <p className="next-round-when">{formatWhen(when, next.date_only)}</p>
        <p className="next-round-what">
          <a href={pageHref('interviews', next.application_id)}>{company(next)}</a>
          <span>
            {kind(next)}
            {next.title && ` · round ${next.round}`}
          </span>
          {next.company && next.job_title && <span className="next-round-job">{next.job_title}</span>}
        </p>
        <PrepareLink
          applicationId={next.application_id}
          eventId={next.event_id}
          sheet={null}
          label={`${kind(next)} at ${company(next)}`}
        />
      </div>
      {later.length > 0 && (
        <ul className="later-rounds" aria-label="After that">
          {later.map((r) => {
            const at = serverDate(r.scheduled_at)
            return (
              <li key={r.event_id}>
                <a className="later-round clickable-row" href={pageHref('interviews', r.application_id)}>
                  <time dateTime={at.toISOString()} title={formatWhen(at, r.date_only)}>
                    {formatShortDay(at)}
                  </time>
                  <span className="later-round-what">
                    <span className="item-title">{company(r)}</span>
                    <span className="later-round-kind">{kind(r)}</span>
                  </span>
                  <ChevronRight className="open-chevron" size={16} aria-hidden="true" />
                </a>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
