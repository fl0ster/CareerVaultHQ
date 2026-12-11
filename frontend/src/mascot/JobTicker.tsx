import type { CSSProperties } from 'react'
import type { QueueJob } from '../queue/api.ts'
import { jobTitle, kindLabel } from '../queue/labels.ts'
import { TICKER_SLOTS, useTickerLane } from '../queue/steady.ts'

/**
 * Incoming jobs, as a ticker beside the worker pill: the next jobs to run ride a conveyor
 * from the left, one at a time, and slide into the pill as the worker takes them. Paced by
 * `useTickerLane`, so a burst of queued jobs still arrives as a steady stream. Decorative: the
 * pill's label names the job being worked on.
 */
export default function JobTicker({ pending }: { pending: QueueJob[] }) {
  const chips = useTickerLane(pending)
  if (chips.length === 0) return null
  return (
    <div className="worker-ticker" aria-hidden="true" style={{ '--slots': TICKER_SLOTS } as CSSProperties}>
      <span className="worker-ticker-track" />
      {chips.map((chip) => (
        <span
          key={chip.job.job_id}
          className={
            chip.leaving ? `ticker-chip leaving-${chip.leaving.to}` : chip.slot === 0 ? 'ticker-chip next' : 'ticker-chip'
          }
          style={{ '--slot': chip.slot } as CSSProperties}
        >
          {jobTitle(chip.job) ?? kindLabel(chip.job)}
        </span>
      ))}
    </div>
  )
}
