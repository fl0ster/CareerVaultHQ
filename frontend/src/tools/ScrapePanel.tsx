import { type FormEvent, useEffect, useState } from 'react'
import { sourcesApi, type Source } from '../sources/api.ts'
import { useScrapeJob } from './useScrapeJob.ts'

function optionLabel(s: Source): string {
  if (s.module_error) return `${s.name} (broken)`
  if (!s.enabled) return `${s.name} (disabled)`
  return s.name
}

export default function ScrapePanel() {
  const [sources, setSources] = useState<Source[]>([])
  const [source, setSource] = useState<string>('')
  const [loadError, setLoadError] = useState<string | null>(null)
  const { job, error, done, running, submitting, start, reset } = useScrapeJob()

  useEffect(() => {
    sourcesApi
      .list()
      .then(setSources)
      .catch((e) => setLoadError(`Could not load sources: ${String(e)}`))
  }, [])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    start(source || null)
  }

  const result = job?.status === 'finished' ? job.result : null
  const shownError = error ?? loadError

  return (
    <>
      <h1 className="title">Job scraper</h1>
      <p>
        Ask the job scraper to scrape now (when it allows it), then pull the new postings from
        the job feed. "All sources" runs every subscribed source; an unsubscribed source can
        still be run by picking it here.
      </p>

      <form onSubmit={submit} className="upload">
        <select value={source} onChange={(e) => setSource(e.target.value)} disabled={submitting}>
          <option value="">All sources</option>
          {sources.map((s) => (
            <option key={s.key} value={s.key} disabled={!!s.module_error}>
              {optionLabel(s)}
            </option>
          ))}
        </select>
        <button type="submit" disabled={running}>
          {submitting ? 'Starting…' : 'Scrape'}
        </button>
        {(job || error) && (
          <button type="button" className="secondary" onClick={reset}>
            Reset
          </button>
        )}
      </form>

      {shownError && <p className="error">{shownError}</p>}

      {job && (
        <section className="job">
          <dl>
            <dt>Job</dt>
            <dd><code>{job.job_id}</code></dd>
            <dt>Source</dt>
            <dd>{job.source ?? 'all'}</dd>
            <dt>Status</dt>
            <dd>
              <span className={`badge ${job.status}`}>{job.status}</span>
              {!done && <span className="spinner" aria-hidden="true" />}
            </dd>
            {job.enqueued_at && (<><dt>Enqueued</dt><dd>{new Date(job.enqueued_at).toLocaleTimeString()}</dd></>)}
            {job.started_at && (<><dt>Started</dt><dd>{new Date(job.started_at).toLocaleTimeString()}</dd></>)}
            {job.ended_at && (<><dt>Ended</dt><dd>{new Date(job.ended_at).toLocaleTimeString()}</dd></>)}
            {job.status === 'finished' && (<><dt>From the feed</dt><dd>{job.count ?? 0} postings</dd></>)}
          </dl>

          {result && (
            <div className="result">
              {result.reset && <p className="muted">The job feed moved to another scraper; it was read from the start.</p>}
              {Object.keys(result.sources).length === 0 ? (
                <p>No subscribed sources.</p>
              ) : (
                <table className="jobs">
                  <thead>
                    <tr><th>Source</th><th>Read</th><th>New jobs</th><th>Already known</th></tr>
                  </thead>
                  <tbody>
                    {Object.entries(result.sources).map(([key, s]) => (
                      <tr key={key}>
                        <td>{key}</td>
                        <td>{s.read}</td>
                        <td>{s.new}</td>
                        <td>{s.duplicates}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          )}

          {job.status === 'failed' && (
            <div className="result">
              <h2>Scrape failed</h2>
              <pre>{job.error ?? 'No error output available.'}</pre>
            </div>
          )}
        </section>
      )}
    </>
  )
}
