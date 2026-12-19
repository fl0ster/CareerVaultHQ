import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ChevronRight } from 'lucide-react'
import { type EvaluatedJob, type EvaluatedJobDetail, jobsApi } from './api.ts'
import RelevanceMeter from './RelevanceMeter.tsx'
import '../applications/applications.css'
import { applicationsApi, currentEvent, isAutoEvent } from '../applications/api.ts'
import StatusBadge from '../applications/StatusBadge.tsx'
import { describeError } from '../cv/api.ts'
import CreateApplicationButton from './CreateApplicationButton.tsx'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import { pageHref } from '../shell/nav.ts'
import '../shell/clickable.css'
import JobDescription from './JobDescription.tsx'
import JobLink from './JobLink.tsx'
import TechPills from './TechPills.tsx'
import ErrorState from '../mascot/ErrorState.tsx'
import LoadingState from '../shell/LoadingState.tsx'
import { qk, queryClient } from '../shell/queryClient.ts'

/** Top-right of the job header: the application's status pill (a link to it), or an
 * "Apply" pill that creates one. */
function JobApplicationPill({
  applicationId,
  evaluationId,
  onCreated,
}: {
  applicationId: number | null
  /** The evaluation an application would be created from; none means it cannot be created here. */
  evaluationId: number | null
  onCreated: (applicationId: number) => void
}) {
  // The same cache entry as the application's own view.
  const query = useQuery({
    queryKey: qk.applications.detail(applicationId ?? -1),
    queryFn: ({ signal }) => applicationsApi.get(applicationId!, signal),
    enabled: applicationId != null,
  })
  const application = query.data ?? null
  const error = query.error && `Could not load the application: ${describeError(query.error)}`

  if (applicationId == null) {
    if (evaluationId == null) return null
    return (
      <div className="job-apply-pill">
        <CreateApplicationButton evaluationId={evaluationId} onCreated={onCreated} />
      </div>
    )
  }

  const chevron = <ChevronRight className="open-chevron" size={16} aria-hidden="true" />
  return (
    <div className="job-apply-pill">
      <a
        className="job-application-link"
        href={pageHref('applications', applicationId)}
        title={error ?? `Open application #${applicationId}`}
      >
        {application ? (
          <StatusBadge status={application.status} auto={isAutoEvent(currentEvent(application))} trailing={chevron} />
        ) : error ? (
          <span className="badge">
            Application #{applicationId}
            {chevron}
          </span>
        ) : (
          <span className="spinner" aria-hidden="true" />
        )}
        <span className="sr-only">Open application #{applicationId}</span>
      </a>
    </div>
  )
}

/** Whether the posting may go in the frame: its scripts run there, so never a page of this app. */
function isForeign(link: string): boolean {
  try {
    return new URL(link).origin !== window.location.origin
  } catch {
    return false
  }
}

type Props = {
  jobId: number
  /** The job as shown in the list, for an instant header while the details load. */
  initial: EvaluatedJob | null
  onBack: () => void
  onOpenCompany: (companyId: string) => void
  onApplicationCreated: (applicationId: number) => void
  /** The job was re-scored against the latest profile from this view. */
  onRescored: (job: EvaluatedJobDetail) => void
  /** Reports the job's title once known (for the breadcrumb), or null when it could not be loaded. */
  onTitle: (title: string | null) => void
}

/** Full details of one evaluated job, shown in place of the list. */
export default function JobView({
  jobId,
  initial,
  onBack,
  onOpenCompany,
  onApplicationCreated,
  onRescored,
  onTitle,
}: Props) {
  // Shown from the cache straight away when the job was opened before; reloaded on opening.
  const query = useQuery({ queryKey: qk.jobs.detail(jobId), queryFn: ({ signal }) => jobsApi.get(jobId, signal) })
  const detail = query.data ?? null
  const error = query.error && describeError(query.error)
  const setDetail = (fresh: EvaluatedJobDetail) => queryClient.setQueryData(qk.jobs.detail(jobId), fresh)
  // Most sites refuse to be framed and the browser does not report it, so the server checks.
  const embeddable = useQuery({
    queryKey: qk.jobs.embeddable(jobId),
    queryFn: ({ signal }) => jobsApi.embeddable(jobId, signal),
    staleTime: 60 * 60_000,
  })
  const [showOriginal, setShowOriginal] = useState(true)
  const [html, setHtml] = useState<string | null>(null)
  const [htmlError, setHtmlError] = useState<string | null>(null)
  // Created from this view; the list copy catches up through onApplicationCreated.
  const [createdId, setCreatedId] = useState<number | null>(null)

  const retry = () => void query.refetch()

  const job = detail ?? initial
  const title = job ? (job.title ?? 'Untitled job') : null
  const failed = error !== null && !job
  useEffect(() => {
    onTitle(failed ? null : title)
  }, [title, failed, onTitle])

  const showHtml = async () => {
    if (html !== null) {
      setHtml(null)
      return
    }
    try {
      const raw = await jobsApi.raw(jobId)
      setHtml(raw.html ?? '')
    } catch (e) {
      setHtmlError(describeError(e))
    }
  }

  const back = (
    <button type="button" className="secondary small detail-back" onClick={onBack}>
      <ArrowLeft size={15} aria-hidden="true" /> Back to jobs
    </button>
  )

  if (!job) {
    return (
      <div className="detail-view detail-status">
        {error ? (
          <ErrorState errors={`Could not load the job: ${error}`} onRetry={retry}>
            {back}
          </ErrorState>
        ) : (
          <LoadingState variant="detail" />
        )}
      </div>
    )
  }

  const evaluation = detail ? detail.evaluation : (initial?.evaluation ?? null)
  const applicationId = createdId ?? job.application_id
  const technologies = detail?.technologies ?? []
  const canEmbed = embeddable.data?.embeddable === true && isForeign(job.link)

  const description = detail && (
    <div className="job-desc">
      {detail.description ? (
        <JobDescription text={detail.description} shown={[job.title, job.company]} />
      ) : (
        <p className="muted">No parsed description.</p>
      )}
    </div>
  )

  return (
    <article className="detail-view job-view" aria-labelledby={`job-${job.id}`}>
      {back}
      <div className="detail-card">
        <header className="job-view-head">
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
                  workMode={job.work_mode}
                  jobId={job.id}
                  companyId={job.company_id}
                  filteredOut={job.company_filtered_out}
                  onRescored={(fresh) => {
                    setDetail(fresh)
                    onRescored(fresh)
                  }}
                />
              )}
              <h2 id={`job-${job.id}`}>
                {title}
                <JobLink href={job.link} title={job.title} />
              </h2>
            </div>
            <div className="job-meta">
              {job.company && (
                <span className="job-company">
                  {job.company_id != null ? (
                    <CompanyTagBadge
                      companyId={job.company_id}
                      tag={job.company_tag}
                      filteredOut={job.company_filtered_out}
                      name={job.company}
                      onOpenCompany={onOpenCompany}
                    />
                  ) : (
                    job.company
                  )}
                </span>
              )}
              <span>{job.source}</span>
            </div>
          </div>
          <JobApplicationPill
            applicationId={applicationId}
            evaluationId={evaluation?.id ?? null}
            onCreated={(id) => {
              setCreatedId(id)
              onApplicationCreated(id)
            }}
          />
        </header>

        <TechPills technologies={technologies} />

        <ErrorState variant="inline" errors={error && `Could not load job details: ${error}`} onRetry={retry} />
        {!detail && !error && <span className="spinner" aria-hidden="true" />}
        {canEmbed ? (
          <div className="dossier">
            <div className="segmented dossier-tabs" role="group" aria-label="Show the posting as">
              {[true, false].map((original) => (
                <button
                  key={String(original)}
                  type="button"
                  className={showOriginal === original ? 'tab active' : 'tab'}
                  aria-pressed={showOriginal === original}
                  onClick={() => setShowOriginal(original)}
                >
                  {original ? 'Original page' : 'Text'}
                </button>
              ))}
            </div>
            <div className="dossier-sheet">
              {showOriginal ? (
                // No top navigation in the sandbox: the site must not replace the app.
                <iframe
                  src={job.link}
                  title={`Original posting: ${title}`}
                  referrerPolicy="no-referrer"
                  sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox"
                />
              ) : (
                description
              )}
            </div>
          </div>
        ) : (
          description
        )}

        {job.has_html && (
          <div className="job-html">
            <button type="button" className="secondary small" onClick={showHtml}>
              {html !== null ? 'Hide raw html' : 'Raw html'}
            </button>
            {htmlError && <p className="error">{htmlError}</p>}
            {html !== null && <pre>{html}</pre>}
          </div>
        )}
      </div>
    </article>
  )
}
