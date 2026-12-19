import { type KeyboardEvent, type ToggleEvent, useId, useLayoutEffect, useRef, useState } from 'react'
import { CalendarDays } from 'lucide-react'
import { DayPicker } from 'react-day-picker'
import 'react-day-picker/style.css'
import { toLocalInput } from '../applications/api.ts'
import { formatWhen } from '../interviews/interviewRounds.ts'
import './dateTimePicker.css'

/** Every half hour of the day, `HH:MM`. */
const TIMES = Array.from({ length: 48 }, (_, i) => `${String(i >> 1).padStart(2, '0')}:${i % 2 ? '30' : '00'}`)
/** Where the list of times starts while none is set. */
const FIRST_TIME = '09:00'

const names = (options: Intl.DateTimeFormatOptions) => (date: Date) => date.toLocaleDateString(undefined, options)
const formatMonth = names({ month: 'long', year: 'numeric' })
const formatWeekday = names({ weekday: 'short' })
const formatPicked = names({ weekday: 'short', day: 'numeric', month: 'short' })
const formatTime = (time: string) =>
  new Date(`2000-01-01T${time}`).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

type Props = {
  /** Local `YYYY-MM-DDTHH:MM` (`toLocalInput`), empty while nothing is set. */
  value: string
  /** Called once, when the panel closes on a changed date; with '' when it was cleared. */
  onChange: (value: string) => void
  label: string
  /** Earliest value that can be picked. */
  min?: string
  /** Offers to clear the date. */
  clearable?: boolean
}

/** A date and time as underlined text, which opens a calendar with the times beside it. Picking
 * the time (or leaving with both set) applies it; Escape cancels. */
export default function DateTimePicker({ value, onChange, label, min, clearable = false }: Props) {
  const id = useId()
  const panel = useRef<HTMLDivElement>(null)
  const times = useRef<HTMLDivElement>(null)
  const cancelled = useRef(false)
  const [open, setOpen] = useState(false)
  const [day, setDay] = useState('')
  const [time, setTime] = useState('')
  const picked = day ? new Date(`${day}T00:00`) : undefined

  const close = () => panel.current?.hidePopover()

  const onToggle = (e: ToggleEvent<HTMLDivElement>) => {
    const opened = e.newState === 'open'
    setOpen(opened)
    if (opened) {
      cancelled.current = false
      setDay(value.slice(0, 10))
      setTime(value.slice(11))
    } else if (!cancelled.current && day && time && `${day}T${time}` !== value) {
      onChange(`${day}T${time}`)
    }
  }

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') cancelled.current = true
  }

  useLayoutEffect(() => {
    if (!open || !times.current) return
    const from = TIMES.findLastIndex((t) => t <= (value.slice(11) || FIRST_TIME))
    times.current.scrollTop = (times.current.children[from] as HTMLElement).offsetTop
  }, [open, value])

  const text = value ? formatWhen(new Date(value)) : 'Not scheduled'
  return (
    <span className="when" onKeyDown={onKeyDown}>
      <button
        type="button"
        className="when-trigger"
        popoverTarget={id}
        aria-haspopup="dialog"
        aria-label={`${label}: ${text}`}
      >
        <CalendarDays size={14} aria-hidden="true" />
        <span>{text}</span>
      </button>
      {/* Focusable, so that a click between its controls leaves Escape working. */}
      <div
        ref={panel}
        id={id}
        popover="auto"
        className="when-panel"
        role="dialog"
        aria-label={label}
        tabIndex={-1}
        onToggle={onToggle}
        data-no-open
      >
        {open && (
          <>
            <DayPicker
              mode="single"
              required
              autoFocus
              fixedWeeks
              showOutsideDays
              navLayout="around"
              weekStartsOn={1}
              defaultMonth={picked}
              selected={picked}
              disabled={min ? { before: new Date(min) } : undefined}
              onSelect={(date) => {
                setDay(toLocalInput(date).slice(0, 10))
                // The time was picked first: this was the last thing missing.
                if (!value && time) close()
              }}
              formatters={{ formatCaption: formatMonth, formatWeekdayName: formatWeekday }}
            />
            <div className="when-times">
              <input
                type="time"
                value={time}
                onChange={(e) => setTime(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter') return
                  // Closing focuses the date, which this key would otherwise click open again.
                  e.preventDefault()
                  if (day && time) close()
                }}
                aria-label="Time"
              />
              {/* Out of the tab order: 48 stops, for what the field above does by keyboard. */}
              <div ref={times} className="when-time-list" role="group" aria-label="Common times">
                {TIMES.map((t) => (
                  <button
                    key={t}
                    type="button"
                    tabIndex={-1}
                    aria-pressed={t === time}
                    disabled={!!min && !!day && `${day}T${t}` < min}
                    onClick={() => {
                      setTime(t)
                      if (day) close()
                    }}
                  >
                    {formatTime(t)}
                  </button>
                ))}
              </div>
            </div>
            <div className="when-foot">
              <span role="status">
                {picked && time
                  ? formatWhen(new Date(`${day}T${time}`))
                  : picked
                    ? `${formatPicked(picked)}: pick a time`
                    : time
                      ? `${formatTime(time)}: pick a day`
                      : 'Pick a day'}
              </span>
              {clearable && value && (
                <button
                  type="button"
                  onClick={() => {
                    cancelled.current = true
                    close()
                    onChange('')
                  }}
                >
                  Clear date
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </span>
  )
}
