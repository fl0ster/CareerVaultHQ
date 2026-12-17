import { useCallback } from 'react'
import './interviews.css'
import { INTERVIEW_STATUS } from '../applications/api.ts'
import ApplicationsLayout from '../applications/ApplicationsLayout.tsx'
import { type ApplicationPageProps, useApplicationList } from '../applications/useApplicationList.ts'
import { type Crumb, pageHref } from '../shell/nav.ts'
import InterviewCard from './InterviewCard.tsx'
import InterviewPrep from './InterviewPrep.tsx'

type Props = ApplicationPageProps & {
  /** The round whose Prepare view is open (`#/interviews/<application>/<round>`). */
  roundId?: string | null
}

/** Applications in the interview stage, as cards; a round's Prepare view opens in place of them. */
export default function InterviewsPage({ detailId, roundId = null, onOpen, onBack, onCrumbsChange }: Props) {
  const prepRound = detailId != null && roundId != null && /^\d+$/.test(roundId) ? Number(roundId) : null
  // In the Prepare view the application's crumb leads back to it, followed by "Prepare".
  const onCrumbs = useCallback(
    (crumbs: Crumb[]) =>
      onCrumbsChange(
        prepRound == null || detailId == null
          ? crumbs
          : [...crumbs.map((c) => ({ ...c, href: pageHref('interviews', detailId) })), { label: 'Prepare' }],
      ),
    [onCrumbsChange, prepRound, detailId],
  )
  const list = useApplicationList({ status: INTERVIEW_STATUS, detailId, onBack, onCrumbsChange: onCrumbs })
  const openPrep = useCallback((applicationId: number, eventId: number) => {
    window.location.hash = `${pageHref('interviews', applicationId)}/${eventId}`
  }, [])

  return (
    <ApplicationsLayout
      list={list}
      onOpen={onOpen}
      onBack={onBack}
      emptyText="No interviews yet. An application shows up here once it moves to the Interview stage: set its status on the Applications tab."
      detail={
        prepRound != null ? (
          <InterviewPrep
            application={list.selected}
            error={list.detailError}
            roundId={prepRound}
            onBack={onBack}
            onChange={list.replace}
          />
        ) : undefined
      }
      renderList={(applications, onOpenCompany) => (
        <ul className="iv-grid">
          {applications.map((a) => (
            <li key={a.id}>
              <InterviewCard
                application={a}
                statuses={list.statuses}
                onOpen={onOpen}
                onOpenCompany={onOpenCompany}
                onPrepare={openPrep}
                onChange={list.replace}
              />
            </li>
          ))}
        </ul>
      )}
    />
  )
}
