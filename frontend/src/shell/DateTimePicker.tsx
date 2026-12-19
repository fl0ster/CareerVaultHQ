import { useRef, useState } from 'react'
import { CalendarDays } from 'lucide-react'
import { DayPicker } from 'react-day-picker'
import 'react-day-picker/style.css'
import { toLocalInput, whenDate } from '../applications/api.ts'
import { formatWhen } from '../interviews/interviewRounds.ts'
import Picker from './Picker.tsx'
import TimeClock from './TimeClock.tsx'
import './dateTimePicker.css'

const names = (options: Intl.DateTimeFormatOptions) => (date: Date) => date.toLocaleDateString(undefined, options)
const formatMonth = names({ month: 'long', year: 'numeric' })
const formatWeekday = names({ weekday: 'short' })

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
  /** With `dateOnly`: the panel stays open once a day is picked, and Done applies it. */
  confirm?: boolean
  /** Shown for the date instead of the day and time, without the icon. */
  text?: string
  disabled?: boolean
}

/** A date and time as underlined text, which opens a calendar with a clock beside it. Done,
 * Enter in the time or a click outside applies what is picked; Cancel and Escape don't. With
 * `dateOnly` there is just the calendar, and picking a day applies it, unless it is to `confirm`. */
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
  confirm = false,
  text,
  disabled = false,
}: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const pickCloses = dateOnly && !confirm
  const [day, setDay] = useState('')
  const [time, setTime] = useState('')
  const picked = day ? new Date(`${day}T00:00`) : undefined
  const next = day && time ? `${day}T${time}` : timeOptional || dateOnly ? day : ''
  const outside = [
    ...(min ? [{ before: new Date(dateOnly ? `${min}T00:00` : min) }] : []),
    ...(max ? [{ after: new Date(`${max}T00:00`) }] : []),
  ]

  return (
    <Picker
      panel={panel}
      icon={text === undefined && <CalendarDays size={14} aria-hidden="true" />}
      text={text ?? (value ? formatWhen(whenDate(value)) : 'Not scheduled')}
      label={label}
      panelClass={dateOnly ? 'when-panel date-only' : 'when-panel'}
      disabled={disabled}
      pickCloses={pickCloses}
      onOpen={() => {
        setDay(value.slice(0, 10))
        setTime(value.slice(11))
      }}
      onApply={() => {
        if (next && next !== value) onChange(next)
      }}
      status={
        !pickCloses && (
          <>
            {day ? formatWhen(whenDate(time ? `${day}T${time}` : day)) : 'Pick a day'}
            {day && !time && !dateOnly && <span className="picker-hint">, no time</span>}
          </>
        )
      }
      ready={!!next}
      clearLabel={clearLabel}
      onClear={clearable && value ? () => onChange('') : undefined}
    >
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
          if (pickCloses) panel.current?.hidePopover()
        }}
        formatters={{ formatCaption: formatMonth, formatWeekdayName: formatWeekday }}
      />
      {!dateOnly && (
        <div className="when-time">
          <TimeClock
            value={time}
            onChange={setTime}
            onDone={() => {
              if (day) panel.current?.hidePopover()
            }}
          />
          {timeOptional &&
            (time ? (
              <button type="button" className="picker-quiet" onClick={() => setTime('')}>
                Clear time
              </button>
            ) : (
              <span className="picker-hint">Time is optional</span>
            ))}
        </div>
      )}
    </Picker>
  )
}
