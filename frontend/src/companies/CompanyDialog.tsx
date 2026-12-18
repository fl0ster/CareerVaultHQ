import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { notifyApplicationsChanged } from '../applications/api.ts'
import NotesEditor from '../notes/NotesEditor.tsx'
import { CompanyTagBadge } from './CompanyTag.tsx'
import './companies.css'
import './tags.css'
import { getCompany, updateCompanyNotes, type CompanyDetail } from './api.ts'
import { setCompanyFilteredOut, useCompanyFilteredOut } from './tags.ts'
import { describeError } from '../cv/api.ts'
import EmptyState from '../mascot/EmptyState.tsx'
import ErrorState from '../mascot/ErrorState.tsx'
import { qk, queryClient } from '../shell/queryClient.ts'

const JOBS_LIMIT = 10

function formatDate(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString()
}

type Props = {
  companyId: string
  onClose: () => void
}

/** Popup with a company's tag, notes and most recently parsed jobs. */
export default function CompanyDialog({ companyId, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  // Shown from the cache straight away when the company was opened before; reloaded on opening.
  const query = useQuery({
    queryKey: qk.companies.detail(companyId),
    queryFn: ({ signal }) => getCompany(companyId, JOBS_LIMIT, signal),
  })
  const detail = query.data ?? null
  const error = query.error && `Could not load the company: ${query.error.message}`
  const [savingFilter, setSavingFilter] = useState(false)
  const [filterError, setFilterError] = useState<string | null>(null)
  const filteredOut = useCompanyFilteredOut(companyId, detail?.filtered_out)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  const closeOnBackdrop = (event: React.MouseEvent<HTMLDialogElement>) => {
    if (event.target === ref.current) onClose()
  }

  return (
    <dialog ref={ref} className="company-dialog" onClose={onClose} onClick={closeOnBackdrop}>
      <header className="company-dialog-head">
        <div className="company-dialog-title">
          <h2>{detail?.name ?? 'Company'}</h2>
          {detail && (
            <div className="company-dialog-meta">
              <CompanyTagBadge companyId={detail.id} tag={detail.tag} filteredOut={detail.filtered_out} />
              <span>
                {detail.job_count} {detail.job_count === 1 ? 'job' : 'jobs'} · first seen{' '}
                {formatDate(detail.created_at)}
              </span>
            </div>
          )}
        </div>
        <button
          type="button"
          className="secondary small company-dialog-close"
          onClick={onClose}
          aria-label="Close"
        >
          ✕
        </button>
      </header>

      <div className="company-dialog-body">
        <ErrorState variant="inline" errors={error} />
        {!detail && !error && <span className="spinner" aria-hidden="true" />}

        {detail && (
          <>
            <section>
              <h3>Notes</h3>
              <NotesEditor
                label="Company notes"
                value={detail.notes}
                placeholder="Notes about this company (shared with its applications)"
                onSave={async (notes) => {
                  const updated = await updateCompanyNotes(detail.id, notes)
                  queryClient.setQueryData<CompanyDetail>(qk.companies.detail(companyId), (prev) =>
                    prev ? { ...prev, notes: updated.notes } : prev,
                  )
                  // Applications show the company's notes too.
                  notifyApplicationsChanged()
                }}
              />
            </section>

            <section>
              <h3>To decide</h3>
              <label className="company-filter-out">
                <input
                  type="checkbox"
                  checked={filteredOut}
                  disabled={savingFilter}
                  onChange={async (e) => {
                    const next = e.target.checked
                    setSavingFilter(true)
                    setFilterError(null)
                    try {
                      await setCompanyFilteredOut(detail.id, next, filteredOut)
                    } catch (err) {
                      setFilterError(describeError(err))
                    } finally {
                      setSavingFilter(false)
                    }
                  }}
                />
                <span>
                  Filter out
                  <span className="company-filter-out-hint">
                    Keep this company's jobs out of To decide. They stay in the job list, with the company crossed out.
                  </span>
                </span>
              </label>
              {filterError && <p className="error">Not saved: {filterError}</p>}
            </section>

            <section>
              <h3>Recent jobs</h3>
              {detail.jobs.length === 0 ? (
                <EmptyState variant="inline">No parsed jobs yet.</EmptyState>
              ) : (
                <ul className="company-jobs">
                  {detail.jobs.map((job) => (
                    <li key={job.parse_result_id}>
                      <a href={job.link} target="_blank" rel="noreferrer">
                        {job.title || job.link}
                      </a>
                      <span className="company-job-meta">
                        {job.source} · {formatDate(job.parsed_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {detail.job_count > detail.jobs.length && (
                <p className="muted company-jobs-more">
                  Showing the {detail.jobs.length} most recent of {detail.job_count}.
                </p>
              )}
            </section>
          </>
        )}
      </div>
    </dialog>
  )
}
