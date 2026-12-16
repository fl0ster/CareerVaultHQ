import type { ReactNode } from 'react'
import { type Application, INTERVIEW_STATUS } from './api.ts'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import InterviewProgress from './InterviewProgress.tsx'
import JobLink from '../jobs/JobLink.tsx'
import RelevanceMeter from '../jobs/RelevanceMeter.tsx'
import type { EvaluatedJobDetail } from '../jobs/api.ts'
import { RowChevron } from '../shell/OpenChevron.tsx'
import { openOnClick } from '../shell/openOnClick.ts'

type Props = {
  application: Application
  onOpen: (id: number) => void
  onOpenCompany: (id: string) => void
  onRescored: (fresh: EvaluatedJobDetail) => void
  /** The controls on the right of the row (status badge, offer answers…). */
  actions: ReactNode
}

/** One application in a list; clicking it opens the application. */
export default function ApplicationRow({ application: a, onOpen, onOpenCompany, onRescored, actions }: Props) {
  return (
    <li data-vt={a.id} className="app-item clickable-row" onClick={openOnClick(() => onOpen(a.id))}>
      <button type="button" className="app-row" onClick={() => onOpen(a.id)}>
        <div className="job-main">
          {a.evaluation && (
            <RelevanceMeter
              relevance={a.evaluation.relevance}
              outdated={a.evaluation.outdated}
              explanation={a.evaluation.explanation}
              growthReach={a.evaluation.growth_reach}
              workModeExcluded={a.evaluation.work_mode_excluded}
              locationExcluded={a.evaluation.location_excluded}
              workMode={a.work_mode_override ?? a.parsed_work_mode}
              jobId={a.job.id}
              onRescored={onRescored}
            />
          )}
          <span className="job-title item-title">
            {a.job.title ?? a.job.link}
            <JobLink href={a.job.link} title={a.job.title} nested />
          </span>
          <div className="job-meta">
            {a.job.company && (
              <span className="job-company">
                <CompanyTagBadge
                  companyId={a.job.company_id}
                  tag={a.job.company_tag}
                  name={a.job.company}
                  onOpenCompany={onOpenCompany}
                />{' '}
              </span>
            )}
          </div>
        </div>
        {/* Clicks anywhere around the badge stay with it instead of opening the row. */}
        <div
          className="app-badges"
          data-no-open
          onClick={(e) => {
            e.stopPropagation()
            e.preventDefault()
          }}
        >
          {a.status?.key === INTERVIEW_STATUS && <InterviewProgress application={a} compact />}
          {actions}
        </div>
      </button>
      {/* Outside the button: its press scale would move the chevron away mid-click. */}
      <RowChevron />
    </li>
  )
}
