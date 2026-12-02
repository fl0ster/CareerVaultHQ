import { useState } from 'react'
import { type Application, INITIAL_ONLY_STATUS } from './api.ts'
import ApplicationRow from './ApplicationRow.tsx'
import ApplicationsLayout from './ApplicationsLayout.tsx'
import ApplicationStatusControl from './ApplicationStatusControl.tsx'
import { type ApplicationPageProps, useApplicationList } from './useApplicationList.ts'

/** Every application, filterable by status. Without a filter, the shortlisted ones (not
 * applied to yet) get their own section on top, like the Jobs inbox. */
export default function ApplicationsPage({ detailId, version, onOpen, onBack, onCrumbsChange }: ApplicationPageProps) {
  const [filter, setFilter] = useState('')
  const list = useApplicationList({ status: filter || undefined, detailId, version, onBack, onCrumbsChange })
  const { statuses, counts } = list

  const renderRows = (applications: Application[], onOpenCompany: (id: string) => void) => (
    <ul className="app-list">
      {applications.map((a) => (
        <ApplicationRow
          key={a.id}
          application={a}
          onOpen={onOpen}
          onOpenCompany={onOpenCompany}
          onRescored={list.rescored}
          actions={
            <ApplicationStatusControl application={a} statuses={statuses} onChange={list.replace} onError={list.setError} />
          }
        />
      ))}
    </ul>
  )

  const renderSplit = (applications: Application[], onOpenCompany: (id: string) => void) => {
    const toApply = applications.filter((a) => a.status?.key === INITIAL_ONLY_STATUS)
    const rest = applications.filter((a) => a.status?.key !== INITIAL_ONLY_STATUS)
    return (
      <>
        {toApply.length > 0 && (
          <section className="job-inbox" aria-labelledby="app-to-apply-heading">
            <div className="job-inbox-head">
              <h2 id="app-to-apply-heading" className="job-inbox-title">
                To apply <span className="job-inbox-count">{toApply.length}</span>
              </h2>
            </div>
            {renderRows(toApply, onOpenCompany)}
          </section>
        )}
        {rest.length > 0 && renderRows(rest, onOpenCompany)}
      </>
    )
  }

  return (
    <ApplicationsLayout
      list={list}
      onOpen={onOpen}
      onBack={onBack}
      filters={
        <select
          className="app-status-filter"
          aria-label="Filter by status"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="">All statuses</option>
          {statuses.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
              {!filter && counts.has(s.key) ? ` (${counts.get(s.key)})` : ''}
            </option>
          ))}
        </select>
      }
      emptyText={
        filter
          ? 'No applications with this status.'
          : 'No applications yet. Open a job on the Jobs tab and choose "Create application".'
      }
      renderList={filter ? renderRows : renderSplit}
    />
  )
}
