import { useEffect, useState } from 'react'
import { BriefcaseBusiness, CircleCheck } from 'lucide-react'
import '../../work-history/work-history.css'
import { daysAgo, WORK_HISTORY_CHANGED, type WorkHistoryEntry, workHistoryApi } from '../../work-history/api.ts'
import JournalComposer from '../../work-history/JournalComposer.tsx'
import { pageHref } from '../../shell/nav.ts'
import Widget from '../Widget.tsx'

/** A position held now: started, with no end date. */
const isCurrentPosition = (e: WorkHistoryEntry) => e.kind === 'job' && e.date_end === null && !e.pending

const today = () => new Date().toLocaleDateString('en-CA') // YYYY-MM-DD in local time

/** Quick entry for today's work journal note on each position held now; a position already
 * logged today shows as done. Renders nothing without a current position. */
export default function WorkJournalWidget() {
  const [current, setCurrent] = useState<WorkHistoryEntry[]>([])

  useEffect(() => {
    let live = true
    const load = () =>
      workHistoryApi
        .list()
        .then((entries) => live && setCurrent(entries.filter(isCurrentPosition)))
        .catch(() => live && setCurrent([]))
    load()
    window.addEventListener(WORK_HISTORY_CHANGED, load)
    return () => {
      live = false
      window.removeEventListener(WORK_HISTORY_CHANGED, load)
    }
  }, [])

  if (current.length === 0) return null
  return (
    <Widget title="Today's work log" span="full" href={pageHref('employment')} linkLabel="Employment">
      <ul className="journal-widget">
        {current.map((role) => (
          <JournalRow key={role.id} role={role} />
        ))}
      </ul>
    </Widget>
  )
}

function JournalRow({ role }: { role: WorkHistoryEntry }) {
  const [adding, setAdding] = useState(false)
  const done = role.last_journal_on === today()

  return (
    <li className="journal-widget-row">
      <div className="journal-widget-head">
        <span className="journal-widget-role">
          <BriefcaseBusiness size={16} aria-hidden="true" />
          {role.role}
          <span className="journal-widget-employer">at {role.employer}</span>
        </span>
        <span className={`journal-widget-last${role.journal_overdue ? ' overdue' : ''}`}>
          {role.last_journal_on ? (
            <>
              Last log{' '}
              <time
                dateTime={role.last_journal_on}
                title={new Date(`${role.last_journal_on}T00:00:00`).toLocaleDateString(undefined, {
                  dateStyle: 'full',
                })}
              >
                {daysAgo(role.last_journal_on)}
              </time>
            </>
          ) : (
            'No logs yet'
          )}
        </span>
      </div>
      {done && !adding ? (
        <p className="journal-widget-done">
          <CircleCheck size={18} aria-hidden="true" />
          <span>Logged for today.</span>
          <button type="button" className="link journal-composer-backdate" onClick={() => setAdding(true)}>
            Add another note
          </button>
        </p>
      ) : (
        <JournalComposer role={role} compact onSaved={() => setAdding(false)} />
      )}
    </li>
  )
}
