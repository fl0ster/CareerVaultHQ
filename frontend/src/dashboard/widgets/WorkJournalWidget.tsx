import { type FormEvent, useEffect, useRef, useState } from 'react'
import { BriefcaseBusiness, Check, CircleCheck, Plus, Send } from 'lucide-react'
import Magpie from '../../mascot/Magpie.tsx'
import {
  addDays,
  daysAgo,
  isCurrentPosition,
  journalApi,
  today,
  WORK_HISTORY_CHANGED,
  type WorkHistoryEntry,
  workHistoryApi,
} from '../../work-history/api.ts'
import { pageHref } from '../../shell/nav.ts'
import Widget from '../Widget.tsx'

const monthYear = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })

/** The note a quick log saves: the picked pills as sentences, then the free text. */
function composeNote(picked: string[], extra: string): string {
  const sentences = picked.map((p) => (/[.!?]$/.test(p) ? p : `${p}.`))
  return [...sentences, extra.trim()].filter(Boolean).join(' ')
}

/**
 * Quick daily check-in for the work journal of each position held now: the LLM's suggested
 * pills (drafted from the latest notes) toggle into the note, a one-line field adds the rest.
 * The full journal lives on the Employment tab. Renders nothing without a current position.
 */
export default function WorkJournalWidget() {
  const [current, setCurrent] = useState<WorkHistoryEntry[]>([])
  const [saving, setSaving] = useState(0)
  const [celebrate, setCelebrate] = useState(false)
  /** Positions whose missing suggestions were already asked for (once per visit). */
  const asked = useRef(new Set<number>())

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

  // Notes logged before suggestions existed: have the worker draft them (they show next visit).
  useEffect(() => {
    for (const role of current) {
      if (role.journal_count > 0 && role.journal_suggestions.length === 0 && !asked.current.has(role.id)) {
        asked.current.add(role.id)
        journalApi.refresh(role.id).catch(() => {}) // no API key or queue: no pills, nothing to report
      }
    }
  }, [current])

  if (current.length === 0) return null
  return (
    <Widget title="Work log" span="full" href={pageHref('employment')} linkLabel="Full journal">
      <div className="quick-log">
        <span className="quick-log-stage" aria-hidden="true">
          <Magpie
            size={56}
            mood={saving > 0 ? 'working' : 'idle'}
            celebrate={celebrate}
            onCelebrateEnd={() => setCelebrate(false)}
          />
        </span>
        <div className="quick-log-main">
          <p className="quick-log-lead">
            Jot down what you did. A line a day builds your work history and keeps your CV current.
          </p>
          <ul className="quick-log-list">
            {current.map((role) => (
              <QuickLogRow
                key={role.id}
                role={role}
                onSaving={(on) => setSaving((n) => n + (on ? 1 : -1))}
                onSaved={() => setCelebrate(true)}
              />
            ))}
          </ul>
        </div>
      </div>
    </Widget>
  )
}

function QuickLogRow({
  role,
  onSaving,
  onSaved,
}: {
  role: WorkHistoryEntry
  onSaving: (on: boolean) => void
  onSaved: () => void
}) {
  const now = today()
  const yesterday = addDays(now, -1)
  const canBackdate = yesterday >= role.date_start
  const [day, setDay] = useState(now)
  const [picked, setPicked] = useState<string[]>([])
  const [extra, setExtra] = useState('')
  const [adding, setAdding] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const logged = new Set(role.journal_recent_days)
  const done = logged.has(day) && !adding
  const dayWord = day === now ? 'today' : 'yesterday'
  const body = composeNote(
    role.journal_suggestions.filter((s) => picked.includes(s)),
    extra,
  )
  const inputId = `quick-log-${role.id}`

  const toggle = (s: string) => setPicked((p) => (p.includes(s) ? p.filter((x) => x !== s) : [...p, s]))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!body || saving) return
    setSaving(true)
    onSaving(true)
    setError(null)
    try {
      await journalApi.add(role.id, body, day === now ? undefined : day)
      setPicked([])
      setExtra('')
      setAdding(false)
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
      onSaving(false)
    }
  }

  return (
    <li className="quick-log-row">
      <header className="quick-log-head">
        <h3 className="quick-log-who">
          <BriefcaseBusiness size={16} aria-hidden="true" />
          <span className="quick-log-employer">{role.employer}</span>
          <span className="quick-log-role">{role.role}</span>
        </h3>
        <p className="quick-log-meta">
          <span>{monthYear(role.date_start)} – now</span>
          <span>
            {role.journal_count} {role.journal_count === 1 ? 'log' : 'logs'}
          </span>
          {role.last_journal_on && (
            <span className={role.journal_overdue ? 'overdue' : undefined}>
              Last{' '}
              <time
                dateTime={role.last_journal_on}
                title={new Date(`${role.last_journal_on}T00:00:00`).toLocaleDateString(undefined, { dateStyle: 'full' })}
              >
                {daysAgo(role.last_journal_on)}
              </time>
            </span>
          )}
        </p>
      </header>

      <div className="quick-log-when">
        <WeekStrip start={role.date_start} logged={logged} selected={day} />
        {canBackdate && (
          <div className="quick-log-day" role="group" aria-label="Day to log">
            {[
              [now, 'Today'],
              [yesterday, 'Yesterday'],
            ].map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={day === value}
                onClick={() => {
                  setDay(value)
                  setAdding(false)
                }}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>

      {done ? (
        <p className="quick-log-done">
          <CircleCheck size={18} aria-hidden="true" />
          <span>Logged for {dayWord}.</span>
          <button type="button" className="link" onClick={() => setAdding(true)}>
            Add more
          </button>
        </p>
      ) : (
        <form className="quick-log-form" onSubmit={submit}>
          {role.journal_suggestions.length > 0 && (
            <div className="quick-log-pills" role="group" aria-label="Suggestions from your recent logs">
              {role.journal_suggestions.map((s) => {
                const on = picked.includes(s)
                return (
                  <button
                    key={s}
                    type="button"
                    className="quick-log-pill"
                    aria-pressed={on}
                    onClick={() => toggle(s)}
                  >
                    {on ? <Check size={14} aria-hidden="true" /> : <Plus size={14} aria-hidden="true" />}
                    {s}
                  </button>
                )
              })}
            </div>
          )}
          <div className="quick-log-entry">
            <label htmlFor={inputId} className="sr-only">
              Work log for {role.role} at {role.employer}, {dayWord}
            </label>
            <input
              id={inputId}
              type="text"
              value={extra}
              placeholder={
                role.journal_suggestions.length > 0 ? 'Anything else?' : `What did you work on ${dayWord}?`
              }
              onChange={(e) => setExtra(e.target.value)}
              maxLength={2000}
              autoComplete="off"
            />
            <button type="submit" className="small" disabled={saving || !body}>
              <Send size={14} aria-hidden="true" /> {saving ? 'Saving…' : 'Log it'}
            </button>
          </div>
          {error && <p className="error">{error}</p>}
          <a className="quick-log-older" href={pageHref('employment', role.id)}>
            Older day or longer note? Open the full journal
          </a>
        </form>
      )}
    </li>
  )
}

/** The last seven days, ending today: which have a log, and the day being logged. */
function WeekStrip({ start, logged, selected }: { start: string; logged: Set<string>; selected: string }) {
  const end = today()
  const days = Array.from({ length: 7 }, (_, i) => addDays(end, i - 6))
  return (
    <ol className="quick-log-week" aria-label="Your last seven days">
      {days.map((d) => {
        const date = new Date(`${d}T00:00:00`)
        const before = d < start
        const has = logged.has(d)
        const name = date.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
        const state = before ? 'before this position' : has ? 'logged' : 'no log'
        return (
          <li
            key={d}
            className={`quick-log-weekday${has ? ' logged' : ''}${before ? ' before' : ''}${d === selected ? ' selected' : ''}`}
            aria-label={`${name}: ${state}`}
            title={`${name}: ${state}`}
          >
            <span className="quick-log-weekday-name" aria-hidden="true">
              {date.toLocaleDateString(undefined, { weekday: 'narrow' })}
            </span>
            <span className="quick-log-dot" aria-hidden="true">
              {has && <Check size={10} strokeWidth={3} />}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
