import ErrorState from '../mascot/ErrorState.tsx'
import LoadingState from '../mascot/LoadingState.tsx'
import ApplicationView from './ApplicationView.tsx'
import type { ApplicationList } from './useApplicationList.ts'

type Props = {
  list: ApplicationList
  onOpenCompany: (id: string) => void
  onBack: () => void
}

/** The open application, or its loading / not-found state, shown in place of the list. */
export default function ApplicationDetailPane({ list, onOpenCompany, onBack }: Props) {
  const { selected, detailError, openId } = list
  if (selected) {
    return (
      <ApplicationView
        key={selected.id}
        application={selected}
        statuses={list.statuses}
        onChange={list.replace}
        onAccepted={list.acceptedInView}
        onOpenCompany={onOpenCompany}
        onBack={onBack}
        onRemoved={() => {
          list.setApplications((prev) => prev?.filter((a) => a.id !== selected.id) ?? prev)
          onBack()
        }}
        onRescored={list.rescored}
      />
    )
  }
  return (
    <div className="detail-view detail-status">
      {detailError || openId == null ? (
        <ErrorState
          errors={`Could not load the application: ${detailError ?? 'not found'}`}
          onRetry={detailError ? list.retry : undefined}
        >
          <button type="button" className="secondary small" onClick={onBack}>
            Back to applications
          </button>
        </ErrorState>
      ) : (
        <LoadingState>Loading the application…</LoadingState>
      )}
    </div>
  )
}
