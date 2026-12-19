import { useCallback, useMemo, useState, type CSSProperties } from 'react'
import type { QueueJob } from '../queue/api.ts'
import { jobCompany, jobTitle, kindLabel } from '../queue/labels.ts'
import { useTickerLane } from '../queue/steady.ts'

/** From one chip to the next: its width and the gap after it. */
const CHIP_PITCH = 164

/**
 * Incoming jobs, as a ticker along the whole top bar: the next jobs to run glide in from the
 * left, pass under the breadcrumb and slip under the worker pill as the worker takes them. The worker paces the feed's
 * evaluations, so the lane just mirrors the queue (`useTickerLane`). Only job offers being
 * evaluated ride in: other tasks (a CV, a feed sync) are listed in the popup alone.
 * Decorative: the pill's label names the job being worked on.
 */
export default function JobTicker({ pending }: { pending: QueueJob[] }) {
  // Memoised: the lane restarts its step whenever it is handed a new array.
  const offers = useMemo(() => pending.filter((job) => jobTitle(job) !== null), [pending])
  // As many chips as it takes to reach the bar's far end (none while the lane is hidden).
  const [slots, setSlots] = useState(0)
  const lane = useCallback((el: HTMLDivElement) => {
    const observer = new ResizeObserver(([entry]) => setSlots(Math.ceil(entry.contentRect.width / CHIP_PITCH)))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  const chips = useTickerLane(offers, slots)
  return (
    <div
      ref={lane}
      // While a chip slides into the pill the others follow on its curve, so none catches it up.
      className={chips.some((c) => c.leaving?.to === 'pill') ? 'worker-ticker handoff' : 'worker-ticker'}
      aria-hidden="true"
      style={{ '--slots': slots, '--chip-pitch': `${CHIP_PITCH}px` } as CSSProperties}
    >
      {chips.map((chip) => (
        <span
          key={chip.job.job_id}
          className={chip.leaving ? `ticker-chip leaving-${chip.leaving.to}` : 'ticker-chip'}
          style={{ '--slot': chip.slot } as CSSProperties}
        >
          <span className="ticker-title">{jobTitle(chip.job)}</span>
          <span className="ticker-sub">{jobCompany(chip.job) ?? kindLabel(chip.job)}</span>
        </span>
      ))}
    </div>
  )
}
