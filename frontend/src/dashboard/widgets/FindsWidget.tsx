import { ChevronRight } from 'lucide-react'
import Magpie from '../../mascot/Magpie.tsx'
import { pageHref } from '../../shell/nav.ts'
import type { DayCount } from '../api.ts'
import DailyJobs from './DailyJobs.tsx'

/** The page's lead: how many finds wait for a decision, beside the jobs that brought them in.
 * The sun and the magpie are there only while something waits. */
export default function FindsWidget({ inbox, days }: { inbox: number; days: DayCount[] }) {
  const waiting = inbox > 0
  const quiet = days.every((d) => d.evaluated === 0)
  return (
    <section className={`dash-card new-finds${waiting ? '' : ' clear'}`} aria-label="New jobs">
      <a className={`finds-review${waiting ? ' sun' : ''}`} href={pageHref('jobs')}>
        {waiting ? (
          <>
            <span className={`finds-count${inbox > 999 ? ' long' : ''}`}>{inbox.toLocaleString()}</span>
            <span className="finds-label">
              {inbox === 1 ? 'job' : 'jobs'} to review
              <ChevronRight size={18} aria-hidden="true" />
            </span>
            {/* Stands on the area's bottom edge, which crops it, looking at the count. */}
            <span className="finds-bird" aria-hidden="true">
              <Magpie mood="idle" still size={150} />
            </span>
          </>
        ) : (
          <>
            <span className="finds-clear">{quiet ? 'Nothing to review yet' : 'All caught up'}</span>
            <span className="finds-label">
              See all jobs
              <ChevronRight size={18} aria-hidden="true" />
            </span>
          </>
        )}
      </a>
      <DailyJobs days={days} />
    </section>
  )
}
