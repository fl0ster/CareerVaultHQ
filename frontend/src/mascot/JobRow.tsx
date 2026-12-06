import type { QueueJob } from '../queue/api.ts'
import { elapsed } from './jobs.ts'

/** One background job in the magpie's panel: what it is, and how long it has run or waited. */
export default function JobRow({
  job,
  label,
  running,
  now,
}: {
  job: QueueJob
  label: string
  running?: boolean
  now: number
}) {
  const since = elapsed(running ? job.started_at : job.enqueued_at, now)
  return (
    <li className={running ? 'queue-job running' : 'queue-job'}>
      {running && <span className="spinner" aria-hidden="true" />}
      <span className="queue-kind">{label}</span>
      <span className="queue-desc" title={job.job_id}>
        {job.description}
      </span>
      {since && <span className="queue-time">{running ? `Running for ${since}` : `Waiting for ${since}`}</span>}
    </li>
  )
}
