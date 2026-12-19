import { ChevronDown } from 'lucide-react'
import '../../applications/applications.css'
import EmptyState from '../../mascot/EmptyState.tsx'
import { type PageId, pageHref } from '../../shell/nav.ts'
import { useStoredState } from '../../shell/useStoredState.ts'
import type { DashboardStats } from '../api.ts'
import SankeyFlow from './SankeyFlow.tsx'

/** `tone`: the application-status colour of the stage (applications.css). */
type Stage = { label: string; value: number; page: PageId; tone: string }

function stages(s: DashboardStats): Stage[] {
  const all: Stage[] = [
    { label: 'To apply', value: s.to_apply, page: 'applications', tone: 'shortlisted' },
    { label: 'Awaiting reply', value: s.awaiting_reply, page: 'applications', tone: 'applied' },
    { label: 'Interviewing', value: s.interviews, page: 'interviews', tone: 'interview' },
    { label: 'Offer', value: s.offers, page: 'offers', tone: 'offer' },
  ]
  // Open applications in a status the user added themselves.
  const other = s.active - all.reduce((sum, stage) => sum + stage.value, 0)
  return other > 0 ? [...all, { label: 'Other', value: other, page: 'applications', tone: 'other' }] : all
}

/** Where the open applications are right now, stage by stage; how all of them went so far (the
 * flow graph) opens below on demand, and stays the way it was left. */
export default function PipelineWidget({ stats }: { stats: DashboardStats }) {
  const [flow, setFlow] = useStoredState('pica-dashboard-flow', ['closed', 'open'], 'closed')
  const open = flow === 'open'
  if (stats.active === 0 && stats.applied === 0) {
    return (
      <section className="dash-card" aria-label="Your applications">
        <EmptyState variant="tip">Your applications show up here once you pick a job to apply to.</EmptyState>
      </section>
    )
  }
  return (
    <section className="dash-card pipeline" aria-labelledby="dash-pipeline">
      <header className="dash-head">
        <h3 id="dash-pipeline">Your applications</h3>
        {stats.applied > 0 && (
          <span className="dash-note">
            {stats.responded} of {stats.applied} sent heard back ({Math.round((stats.responded / stats.applied) * 100)}%)
          </span>
        )}
      </header>
      <ol className="pipeline-stages">
        {stages(stats).map((s) => (
          <li key={s.label}>
            <a className={`pipeline-stage${s.value === 0 ? ' none' : ''}`} href={pageHref(s.page)}>
              <span className="pipeline-value">{s.value.toLocaleString()}</span>
              <span className={`badge app-status ${s.tone}`}>{s.label}</span>
            </a>
          </li>
        ))}
      </ol>
      {stats.flow.links.length > 0 && (
        <>
          <button
            type="button"
            className="flow-toggle"
            aria-expanded={open}
            aria-controls="dash-flow"
            onClick={() => setFlow(open ? 'closed' : 'open')}
          >
            {open ? 'Hide full flow' : 'Show full flow'}
            <ChevronDown size={16} aria-hidden="true" />
          </button>
          <div id="dash-flow" hidden={!open}>
            {open && <SankeyFlow flow={stats.flow} />}
          </div>
        </>
      )}
    </section>
  )
}
