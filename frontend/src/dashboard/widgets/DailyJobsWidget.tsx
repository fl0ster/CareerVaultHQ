import type { DayCount } from '../api.ts'
import Widget from '../Widget.tsx'

const date = (day: string) => new Date(`${day}T00:00:00`)
const dayLabel = (day: string) => date(day).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
const tickLabel = (day: string) => date(day).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' })

/** New jobs evaluated per day over the last two weeks, today last; the relevant ones are
 * drawn inside each day's bar so the share stands out. */
export default function DailyJobsWidget({ days }: { days: DayCount[] }) {
  const max = Math.max(1, ...days.map((d) => d.evaluated))
  const total = days.reduce((sum, d) => sum + d.evaluated, 0)
  const totalRelevant = days.reduce((sum, d) => sum + d.relevant, 0)
  const today = days[days.length - 1]
  const avg = days.length ? total / days.length : 0
  return (
    <Widget title="Jobs coming in" span={2}>
      <p className="widget-headline">
        <strong>{today?.evaluated ?? 0}</strong> new today · {today?.relevant ?? 0} relevant{' '}
        <span className="widget-muted">
          · avg {avg.toFixed(avg < 10 ? 1 : 0)}/day, {totalRelevant} relevant in {days.length} days
        </span>
      </p>
      <ul className="daily">
        {days.map((d, i) => (
          <li
            key={d.day}
            className="daily-col"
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
              {/* Every other day, always including today. */}
              {(days.length - 1 - i) % 2 === 0 ? tickLabel(d.day) : ''}
            </span>
          </li>
        ))}
      </ul>
      <p className="daily-legend" aria-hidden>
        <span className="daily-key daily-key--new" /> New{' '}
        <span className="daily-key daily-key--relevant" /> Relevant
      </p>
    </Widget>
  )
}
