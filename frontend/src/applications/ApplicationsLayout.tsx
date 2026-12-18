import { type ReactNode, useState } from 'react'
import './applications.css'
import '../cv/cv.css'
import '../jobs/jobs.css'
import '../companies/tags.css'
import type { Application } from './api.ts'
import CompanyDialog from '../companies/CompanyDialog.tsx'
import ApplicationDetailPane from './ApplicationDetailPane.tsx'
import ApplicationRow from './ApplicationRow.tsx'
import ApplicationsToolbar from './ApplicationsToolbar.tsx'
import Confetti from './Confetti.tsx'
import type { ApplicationList } from './useApplicationList.ts'
import EmptyState from '../mascot/EmptyState.tsx'
import ErrorState from '../mascot/ErrorState.tsx'
import LoadingState from '../shell/LoadingState.tsx'

type Props = {
  list: ApplicationList
  onOpen: (id: number) => void
  onBack: () => void
  /** Page-specific controls in the toolbar, after the search box. */
  filters?: ReactNode
  /** Shown when the list is empty and no search is active. */
  emptyText: string
  /** The controls on the right of each row of the default list. */
  renderActions?: (application: Application) => ReactNode
  /** Replaces the default row list (e.g. with cards); gets the company popup opener. */
  renderList?: (applications: Application[], onOpenCompany: (id: string) => void) => ReactNode
  /** Shown in place of the application view while a detail is open (e.g. a round's Prepare view);
   * gets the company popup opener. */
  renderDetail?: (onOpenCompany: (id: string) => void) => ReactNode
}

/** The frame shared by the application list pages: toolbar, list, the open application in
 * place of the list, and the company popup. */
export default function ApplicationsLayout({
  list,
  onOpen,
  onBack,
  filters,
  emptyText,
  renderActions,
  renderList,
  renderDetail,
}: Props) {
  const { applications, detailOpen } = list
  // Company popup; also opens over the application view.
  const [companyId, setCompanyId] = useState<string | null>(null)
  // Nothing loaded yet: only the waiting magpie shows, without the search box and filters.
  const firstLoad = applications === null && list.loadErrors.length === 0

  return (
    <div className="app-page">
      {list.celebrations > 0 && <Confetti key={list.celebrations} />}
      {detailOpen &&
        (renderDetail?.(setCompanyId) ?? (
          <ApplicationDetailPane list={list} onOpenCompany={setCompanyId} onBack={onBack} />
        ))}

      {/* The list stays mounted under an open application so its filters and search survive. */}
      <div hidden={detailOpen}>
        {!firstLoad && (
          <ApplicationsToolbar search={list.searchInput} onSearchChange={list.setSearchInput} active={!detailOpen}>
            {filters}
          </ApplicationsToolbar>
        )}

        <ErrorState
          errors={list.loadErrors}
          onRetry={list.retry}
          variant={applications?.length ? 'inline' : 'page'}
        />
        {list.error && <p className="error">{list.error}</p>}

        {firstLoad && <LoadingState />}

        {applications !== null && applications.length === 0 && list.loadErrors.length === 0 && (
          <EmptyState variant={list.search ? 'inline' : 'page'}>
            {list.search ? 'No applications match your search.' : emptyText}
          </EmptyState>
        )}

        {renderList ? (
          applications && applications.length > 0 && renderList(applications, setCompanyId)
        ) : (
          <ul className="app-list">
            {applications?.map((a) => (
              <ApplicationRow
                key={a.id}
                application={a}
                onOpen={onOpen}
                onOpenCompany={setCompanyId}
                onRescored={list.rescored}
                actions={renderActions?.(a)}
              />
            ))}
          </ul>
        )}
      </div>

      {companyId != null && (
        <CompanyDialog key={companyId} companyId={companyId} onClose={() => setCompanyId(null)} />
      )}
    </div>
  )
}
