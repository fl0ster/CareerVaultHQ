import { type KeyboardEvent, type ToggleEvent, useId, useLayoutEffect, useRef, useState } from 'react'
import { CalendarDays } from 'lucide-react'
import { DayPicker } from 'react-day-picker'
import 'react-day-picker/style.css'
import { toLocalInput, whenDate } from '../applications/api.ts'
import { formatWhen } from '../interviews/interviewRounds.ts'
import TimeClock from './TimeClock.tsx'
import './dateTimePicker.css'

const names = (options: Intl.DateTimeFormatOptions) => (date: Date) => date.toLocaleDateString(undefined, options)
const formatMonth = names({ month: 'long', year: 'numeric' })
const formatWeekday = names({ weekday: 'short' })

/** Puts the panel under the text, or over it where there is no room, always inside the window.
 * By hand, as Safari 26 stretches a popover placed by CSS anchors to the window's height. */
function place(panel: HTMLElement, text: HTMLElement) {
  const at = text.getBoundingClientRect()
  const { clientWidth, clientHeight } = document.documentElement
  const { offsetWidth, offsetHeight } = panel
  const gap = 6
  const edge = 8
  const below = at.bottom + gap
  const top = below + offsetHeight <= clientHeight - edge ? below : at.top - gap - offsetHeight
  panel.style.left = `${Math.max(edge, Math.min(at.left, clientWidth - offsetWidth - edge))}px`
  panel.style.top = `${Math.max(edge, Math.min(top, clientHeight - offsetHeight - edge))}px`
}

type Props = {
  /** Local `YYYY-MM-DDTHH:MM`, `YYYY-MM-DD` for a day without a time, empty while nothing is set. */
  value: string
  /** Called once, when the panel closes on a changed date; with '' when it was cleared. */
  onChange: (value: string) => void
  label: string
  /** Earliest day that can be picked (and time, which the caller checks). */
  min?: string
  /** The time can be left out. */
  timeOptional?: boolean
  /** Offers to clear the date. */
  clearable?: boolean
  /** What clearing it says ("Clear date"). */
  clearLabel?: string
  /** Latest day that can be picked. */
  max?: string
  /** A day alone, without the clock: picking it applies it. The month and year can be picked too, as
   * such a day may be years away. */
  dateOnly?: boolean
  /** Shown for the date instead of the day and time, without the icon. */
  text?: string
  disabled?: boolean
}

/** A date and time as underlined text, which opens a calendar with a clock beside it. Picking the
 * minutes, Done or a click outside applies what is picked; Cancel and Escape don't. With `dateOnly`
 * there is just the calendar. */
export default function DateTimePicker({
  value,
  onChange,
  label,
  min,
  max,
  timeOptional = false,
  clearable = false,
  clearLabel = 'Clear date',
  dateOnly = false,
  text: ownText,
  disabled = false,
}: Props) {
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const cancelled = useRef(false)
  const [open, setOpen] = useState(false)
  const [day, setDay] = useState('')
  const [time, setTime] = useState('')
  const picked = day ? new Date(`${day}T00:00`) : undefined
  const next = day && time ? `${day}T${time}` : timeOptional || dateOnly ? day : ''

  const close = () => panel.current?.hidePopover()
  const cancel = () => {
    cancelled.current = true
    close()
  }

  const onToggle = (e: ToggleEvent<HTMLDivElement>) => {
    const opened = e.newState === 'open'
    setOpen(opened)
    if (opened) {
      cancelled.current = false
      setDay(value.slice(0, 10))
      setTime(value.slice(11))
    } else if (!cancelled.current && next && next !== value) {
      onChange(next)
    }
  }

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') cancelled.current = true
  }

  useLayoutEffect(() => {
    if (!open || !panel.current) return
    const follow = () => {
      if (panel.current && trigger.current) place(panel.current, trigger.current)
    }
    // At once, and as what is picked changes its size.
    const observer = new ResizeObserver(follow)
    observer.observe(panel.current)
    window.addEventListener('scroll', follow, true)
    window.addEventListener('resize', follow)
    return () => {
      observer.disconnect()
      window.removeEventListener('scroll', follow, true)
      window.removeEventListener('resize', follow)
    }
  }, [open])

  const text = ownText ?? (value ? formatWhen(whenDate(value)) : 'Not scheduled')
  const outside = [
    ...(min ? [{ before: new Date(dateOnly ? `${min}T00:00` : min) }] : []),
    ...(max ? [{ after: new Date(`${max}T00:00`) }] : []),
  ]
  return (
    <span className="when" onKeyDown={onKeyDown}>
      <button
        ref={trigger}
        type="button"
        className="when-trigger"
        popoverTarget={id}
        disabled={disabled}
        aria-haspopup="dialog"
        aria-label={`${label}: ${text}`}
      >
        {ownText === undefined && <CalendarDays size={14} aria-hidden="true" />}
        <span>{text}</span>
      </button>
      {/* Focusable, so that a click between its controls leaves Escape working. */}
      <div
        ref={panel}
        id={id}
        popover="auto"
        className={dateOnly ? 'when-panel date-only' : 'when-panel'}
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
              disabled={outside}
              {...(dateOnly && {
                captionLayout: 'dropdown',
                reverseYears: true,
                startMonth: new Date(min ? `${min}T00:00` : '1950-01-01T00:00'),
                endMonth: max ? new Date(`${max}T00:00`) : new Date(new Date().getFullYear() + 10, 11),
              })}
              onSelect={(date) => {
                setDay(toLocalInput(date).slice(0, 10))
                if (dateOnly) close()
              }}
              formatters={{ formatCaption: formatMonth, formatWeekdayName: formatWeekday }}
            />
            {!dateOnly && (
              <div className="when-time">
                <TimeClock
                  value={time}
                  onChange={setTime}
                  onDone={() => {
                    if (day) close()
                  }}
                />
                {timeOptional &&
                  (time ? (
                    <button type="button" className="when-quiet" onClick={() => setTime('')}>
                      Clear time
                    </button>
                  ) : (
                    <span className="when-hint">Time is optional</span>
                  ))}
              </div>
            )}
            <div className="when-foot">
              {!dateOnly && (
                <span role="status">
                  {day ? formatWhen(whenDate(time ? `${day}T${time}` : day)) : 'Pick a day'}
                  {day && !time && <span className="when-hint">, no time</span>}
                </span>
              )}
              {clearable && value && (
                <button
                  type="button"
                  className="when-quiet"
                  onClick={() => {
                    cancel()
                    onChange('')
                  }}
                >
                  {clearLabel}
                </button>
              )}
              <button type="button" className="when-action secondary" onClick={cancel}>
                Cancel
              </button>
              {!dateOnly && (
                <button type="button" className="when-action" onClick={close} disabled={!next}>
                  Done
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </span>
  )
}
