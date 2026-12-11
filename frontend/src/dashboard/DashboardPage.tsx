import { type ComponentType, Fragment } from 'react'
import './dashboard.css'
import ErrorState from '../mascot/ErrorState.tsx'
import type { DashboardStats } from './api.ts'
import { useDashboardStats } from './useDashboardStats.ts'
import SankeyWidget from './widgets/SankeyWidget.tsx'
import StatTilesWidget from './widgets/StatTilesWidget.tsx'
import UpcomingInterviewsWidget from './widgets/UpcomingInterviewsWidget.tsx'
import WeeklyActivityWidget from './widgets/WeeklyActivityWidget.tsx'
import WorkJournalWidget from './widgets/WorkJournalWidget.tsx'

/** The dashboard's widgets, in display order. Each takes the shared stats and picks what it
 * needs; add a widget by appending it here. */
const WIDGETS: { id: string; Component: ComponentType<{ stats: DashboardStats }> }[] = [
  { id: 'stats', Component: StatTilesWidget },
  { id: 'flow', Component: ({ stats }) => <SankeyWidget flow={stats.flow} /> },
  { id: 'weekly', Component: ({ stats }) => <WeeklyActivityWidget weeks={stats.weekly_applied} /> },
  { id: 'upcoming', Component: ({ stats }) => <UpcomingInterviewsWidget rounds={stats.upcoming} /> },
]

/** The home page: widgets summarising the job search. (A new account is set up in the
 * onboarding wizard before it ever gets here.) */
export default function DashboardPage() {
  const { stats, error, retry } = useDashboardStats()
  if (!stats) {
    return error ? (
      <ErrorState errors={`Could not load the dashboard: ${error}`} onRetry={retry} />
    ) : (
      <div className="dashboard" aria-busy="true">
        {WIDGETS.map((w) => (
          <div key={w.id} className={`widget widget--skeleton widget--${w.id}`} />
        ))}
      </div>
    )
  }
  return (
    <div className="dashboard">
      {WIDGETS.map(({ id, Component }) => (
        <Fragment key={id}>
          <Component stats={stats} />
          {/* Under the headline tiles; loads its own data and shows only while a position is held. */}
          {id === 'stats' && <WorkJournalWidget />}
        </Fragment>
      ))}
    </div>
  )
}
