import '../shell/skeleton.css'
import './dashboard.css'
import ErrorState from '../mascot/ErrorState.tsx'
import { isCurrentPosition } from '../work-history/api.ts'
import { useWorkHistory } from '../work-history/queries.ts'
import { useDashboardStats } from './useDashboardStats.ts'
import FindsWidget from './widgets/FindsWidget.tsx'
import PipelineWidget from './widgets/PipelineWidget.tsx'
import UpcomingInterviewsWidget from './widgets/UpcomingInterviewsWidget.tsx'
import WorkJournalWidget from './widgets/WorkJournalWidget.tsx'

/**
 * The home page, split like the side menu: Work Nest (the journal, only while a position is
 * held), then Job Search. New finds lead it; the next interviews stand beside them only while
 * something is scheduled; where the applications are now closes it. (A new account is set up in
 * the onboarding wizard before it ever gets here.)
 */
export default function DashboardPage() {
  const { stats, error, retry } = useDashboardStats()
  const history = useWorkHistory()
  if (error && !stats) {
    return <ErrorState errors={`Could not load the dashboard: ${error}`} onRetry={retry} />
  }
  // The journal sits on top, so its positions are waited for: it would push the page down
  // otherwise. A failed load just leaves it out.
  if (!stats || (history.isPending && history.failureCount === 0)) return <Skeleton />

  const positions = (history.data ?? []).filter(isCurrentPosition)
  return (
    <div className="dashboard">
      {positions.length > 0 && (
        <section className="dash-section" aria-labelledby="dash-work">
          <h2 id="dash-work" className="dash-label">
            Work Nest
          </h2>
          <WorkJournalWidget positions={positions} />
        </section>
      )}
      <section className="dash-section" aria-labelledby="dash-search">
        {/* With nothing to set it apart from, the label is for screen readers only. */}
        <h2 id="dash-search" className={positions.length > 0 ? 'dash-label' : 'sr-only'}>
          Job Search
        </h2>
        <div className={`dash-cols${stats.upcoming.length > 0 ? ' with-side' : ''}`}>
          <FindsWidget inbox={stats.jobs_inbox} days={stats.daily_jobs} />
          {stats.upcoming.length > 0 && <UpcomingInterviewsWidget rounds={stats.upcoming} />}
        </div>
        <PipelineWidget stats={stats} />
      </section>
    </div>
  )
}

function Skeleton() {
  return (
    <div className="dashboard" aria-busy="true">
      <div className="dash-section">
        <div className="dash-skeleton skeleton new-finds" />
        <div className="dash-skeleton skeleton" />
      </div>
    </div>
  )
}
