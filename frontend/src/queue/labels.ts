import type { QueueJob } from './api.ts'

const KIND_LABELS: Record<string, string> = {
  ingest_postings: 'Feed sync',
  scrape: 'Scrape',
  parse_job: 'Parse',
  evaluate_parse_results: 'Evaluating',
  evaluate_feed_job: 'Evaluating',
  rescore_parse_results: 'Re-evaluating',
  rescore_recent_jobs: 'Re-evaluating',
  evaluate_pending_jobs: 'Catch-up evaluation',
  compile_latex: 'Compile LaTeX',
  generate_cv: 'Generate CV',
  prepare_interview: 'Interview prep',
  check_rejection_mails: 'Gmail check',
  cleanup_old_jobs: 'Cleanup',
}

/** What kind of work a queue job is, e.g. "Evaluating" or "Generate CV". */
export function kindLabel(job: QueueJob): string {
  return KIND_LABELS[job.kind] ?? job.kind
}

/** The job offer a queue job works on (scoring and re-scoring carry it), if any. */
export function jobTitle(job: QueueJob): string | null {
  return typeof job.meta.title === 'string' && job.meta.title ? job.meta.title : null
}

export function jobCompany(job: QueueJob): string | null {
  return typeof job.meta.company === 'string' && job.meta.company ? job.meta.company : null
}

/** A readable line for a queue job: the offer's title and company, else the task's description. */
export function jobLabel(job: QueueJob): string {
  const title = jobTitle(job)
  if (!title) return job.description
  const company = jobCompany(job)
  return company ? `${title} · ${company}` : title
}
