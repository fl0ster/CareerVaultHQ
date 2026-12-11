import type { CSSProperties } from 'react'
import type { QueueJob } from '../queue/api.ts'
import { jobCompany, jobTitle, kindLabel } from '../queue/labels.ts'
import { TICKER_SLOTS, useTickerLane } from '../queue/steady.ts'

/**
 * Incoming jobs, as a ticker beside the worker pill: the next jobs to run glide in from the
 * left and slip under the pill as the worker takes them. The worker paces the feed's
 * evaluations, so the lane just mirrors the queue (`useTickerLane`). Decorative: the
 * pill's label names the job being worked on.
 */
export default function JobTicker({ pending }: { pending: QueueJob[] }) {
  const chips = useTickerLane(pending)
  if (chips.length === 0) return null
  return (
    <div
      // While a chip slides into the pill the others follow on its curve, so none catches it up.
      className={chips.some((c) => c.leaving?.to === 'pill') ? 'worker-ticker handoff' : 'worker-ticker'}
      aria-hidden="true"
      style={{ '--slots': TICKER_SLOTS } as CSSProperties}
    >
      {chips.map((chip) => (
        <span
          key={chip.job.job_id}
          className={chip.leaving ? `ticker-chip leaving-${chip.leaving.to}` : 'ticker-chip'}
          style={{ '--slot': chip.slot } as CSSProperties}
        >
          <span className="ticker-title">{jobTitle(chip.job) ?? kindLabel(chip.job)}</span>
          <span className="ticker-sub">{jobTitle(chip.job) ? (jobCompany(chip.job) ?? kindLabel(chip.job)) : 'Queued'}</span>
        </span>
      ))}
    </div>
  )
}
