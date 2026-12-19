import EmptyState from '../../mascot/EmptyState.tsx'
import type { DayCount } from '../api.ts'

const date = (day: string) => new Date(`${day}T00:00:00`)
const dayLabel = (day: string) => date(day).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
const tickLabel = (day: string) => date(day).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' })

/** New jobs evaluated per day over the last two weeks, today last; the relevant ones are
 * drawn inside each day's bar so the share stands out. */
export default function DailyJobs({ days }: { days: DayCount[] }) {
  const max = Math.max(1, ...days.map((d) => d.evaluated))
  const total = days.reduce((sum, d) => sum + d.evaluated, 0)
  const today = days[days.length - 1]
  if (total === 0) {
    return (
      <div className="finds-incoming">
        <header className="dash-head">
          <h3>Jobs coming in</h3>
        </header>
        <EmptyState variant="tip">No new jobs in the last two weeks. Each day’s finds are counted here.</EmptyState>
      </div>
    )
  }
  const avg = total / days.length
  return (
    <div className="finds-incoming">
      <header className="dash-head">
        <h3>Jobs coming in</h3>
        <span className="dash-note">about {avg.toFixed(avg < 10 ? 1 : 0)} a day</span>
      </header>
      <p className="daily-today">
        <strong>{today?.evaluated ?? 0}</strong> new today,{' '}
        <span className="daily-today-relevant">{today?.relevant ?? 0} relevant</span>
      </p>
      <ul className="daily">
        {days.map((d, i) => {
          const isToday = i === days.length - 1
          return (
            <li
              key={d.day}
              className={`daily-col${isToday ? ' today' : ''}`}
              tabIndex={0}
              aria-label={`${dayLabel(d.day)}: ${d.evaluated} new, ${d.relevant} relevant`}
            >
              <span className="daily-tip" aria-hidden>
                {d.evaluated}
                <span className="daily-tip-relevant"> / {d.relevant}</span>
              </span>
              <span className="daily-plot" aria-hidden>
                <span className="daily-bar" style={{ height: `${(d.evaluated / max) * 100}%` }}>
                  <span
                    className="daily-bar-relevant"
                    style={{ height: d.evaluated ? `${(d.relevant / d.evaluated) * 100}%` : 0 }}
                  />
                </span>
              </span>
              <span className="daily-x" aria-hidden>
                {/* Every third day, counted back from today. */}
                {isToday ? 'Today' : (days.length - 1 - i) % 3 === 0 ? tickLabel(d.day) : ''}
              </span>
            </li>
          )
        })}
      </ul>
      <p className="daily-legend" aria-hidden>
        <span className="daily-key daily-key--new" /> New <span className="daily-key daily-key--relevant" /> Relevant
      </p>
    </div>
  )
}
