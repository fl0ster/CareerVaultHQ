import type { CSSProperties } from 'react'
import type { QueueJob } from '../queue/api.ts'
import { jobCompany, jobTitle, kindLabel } from '../queue/labels.ts'
import { TICKER_SLOTS, useTickerLane } from '../queue/steady.ts'

/**
 * Incoming jobs, as a ticker beside the worker pill: the next jobs to run glide in from the
 * left, one at a time, and slip under the pill as the worker takes them. Paced by
 * `useTickerLane`, so a burst of queued jobs still arrives as a steady stream. Decorative: the
 * pill's label names the job being worked on.
 */
export default function JobTicker({ pending }: { pending: QueueJob[] }) {
  const chips = useTickerLane(pending)
  if (chips.length === 0) return null
  return (
    <div className="worker-ticker" aria-hidden="true" style={{ '--slots': TICKER_SLOTS } as CSSProperties}>
      {chips.map((chip) => (
        <span
          key={chip.job.job_id}
          className={
            chip.leaving ? `ticker-chip leaving-${chip.leaving.to}` : chip.slot === 0 ? 'ticker-chip next' : 'ticker-chip'
          }
          style={{ '--slot': chip.slot } as CSSProperties}
        >
          <span className="ticker-title">{jobTitle(chip.job) ?? kindLabel(chip.job)}</span>
          <span className="ticker-sub">{jobTitle(chip.job) ? (jobCompany(chip.job) ?? kindLabel(chip.job)) : 'Queued'}</span>
        </span>
      ))}
    </div>
  )
}
