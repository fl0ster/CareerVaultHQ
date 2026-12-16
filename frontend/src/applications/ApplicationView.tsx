import { useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import { type Application, type ApplicationStatus } from './api.ts'
import ApplicationStatusControl from './ApplicationStatusControl.tsx'
import ApplicationDetail from './ApplicationDetail.tsx'
import { type EvaluatedJobDetail, jobsApi } from '../jobs/api.ts'
import RelevanceMeter from '../jobs/RelevanceMeter.tsx'
import JobLink from '../jobs/JobLink.tsx'
import '../jobs/jobs.css'

type Props = {
  application: Application
  statuses: ApplicationStatus[]
  onChange: (application: Application) => void
  /** The offer was accepted (the application is now `ACCEPTED`). */
  onAccepted: (application: Application) => void
  onOpenCompany: (companyId: string) => void
  onBack: () => void
  /** The application was deleted from its status history (Shortlisted reverted). */
  onRemoved?: () => void
  /** The job was re-scored from the relevance meter. */
  onRescored?: (job: EvaluatedJobDetail) => void
}

/** Full details of one application, shown in place of the list. */
export default function ApplicationView({
  application,
  statuses,
  onChange,
  onAccepted,
  onOpenCompany,
  onBack,
  onRemoved,
  onRescored,
}: Props) {
  const { job, evaluation } = application
  const [statusError, setStatusError] = useState<string | null>(null)

  // Technologies and the parsed description live on the job's parse result, which only the
  // job detail carries. `undefined`: still loading; `null`: no description (or it failed).
  const [technologies, setTechnologies] = useState<string[]>([])
  const [description, setDescription] = useState<string | null | undefined>(undefined)
  useEffect(() => {
    const controller = new AbortController()
    jobsApi
      .get(job.id, controller.signal)
      .then((detail) => {
        setTechnologies(detail.technologies ?? [])
        setDescription(detail.description)
      })
      .catch(() => {
        // Both are optional: leave the pills out, show "no description".
        if (!controller.signal.aborted) setDescription(null)
      })
    return () => controller.abort()
  }, [job.id])

  return (
    <article className="detail-view app-view" aria-labelledby={`application-${application.id}`}>
      <button type="button" className="secondary small detail-back" onClick={onBack}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to applications
      </button>
      <div className="detail-card">
        <header className="job-dialog-head app-view-head">
          <div className="job-main">
            <div className="detail-title">
              {evaluation && (
                <RelevanceMeter
                  relevance={evaluation.relevance}
                  outdated={evaluation.outdated}
                  explanation={evaluation.explanation}
                  growthReach={evaluation.growth_reach}
                  workModeExcluded={evaluation.work_mode_excluded}
                  locationExcluded={evaluation.location_excluded}
                  workMode={application.work_mode_override ?? application.parsed_work_mode}
                  jobId={job.id}
                  onRescored={onRescored}
                />
              )}
              <h2 id={`application-${application.id}`} className="vt-title">
                {job.title ?? 'Untitled job'}
                <JobLink href={job.link} title={job.title} />
              </h2>
            </div>
            <div className="job-meta">
              {job.company && (
                <span className="job-company">
                  <CompanyTagBadge
                    companyId={job.company_id}
                    tag={job.company_tag}
                    name={job.company}
                    onOpenCompany={onOpenCompany}
                  />{' '}
                </span>
              )}
            </div>
          </div>
          <div className="app-badges app-view-status">
            <ApplicationStatusControl
              application={application}
              statuses={statuses}
              onChange={onChange}
              onError={setStatusError}
            />
          </div>
        </header>
        {statusError && <p className="error">{statusError}</p>}

        <ApplicationDetail
          key={application.id}
          application={application}
          statuses={statuses}
          technologies={technologies}
          description={description}
          onChange={onChange}
          onAccepted={onAccepted}
          onRemoved={onRemoved}
        />
      </div>
    </article>
  )
}
