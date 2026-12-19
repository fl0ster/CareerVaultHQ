import { useRef, useState } from 'react'
import { CalendarDays } from 'lucide-react'
import { whenDate } from '../applications/api.ts'
import { formatWhen } from '../interviews/interviewRounds.ts'
import Calendar from './Calendar.tsx'
import Picker from './Picker.tsx'
import TimeClock from './TimeClock.tsx'
import './dateTimePicker.css'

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

/** A date and time as underlined text, which opens a calendar with a clock beside it. Done,
 * Enter in the time or a click outside applies what is picked; Cancel and Escape don't. With
 * `dateOnly` there is just the calendar, and picking a day applies it. */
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
  text,
  disabled = false,
}: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const [day, setDay] = useState('')
  const [time, setTime] = useState('')
  const next = day && time ? `${day}T${time}` : timeOptional || dateOnly ? day : ''

  return (
    <Picker
      panel={panel}
      icon={text === undefined && <CalendarDays size={14} aria-hidden="true" />}
      text={text ?? (value ? formatWhen(whenDate(value)) : 'Not scheduled')}
      label={label}
      panelClass={dateOnly ? 'when-panel date-only' : 'when-panel'}
      disabled={disabled}
      pickCloses={dateOnly}
      onOpen={() => {
        setDay(value.slice(0, 10))
        setTime(value.slice(11))
      }}
      onApply={() => {
        if (next && next !== value) onChange(next)
      }}
      status={
        !dateOnly && (
          <>
            {day ? formatWhen(whenDate(time ? `${day}T${time}` : day)) : 'Pick a day'}
            {day && !time && <span className="picker-hint">, no time</span>}
          </>
        )
      }
      ready={!!next}
      clearLabel={clearLabel}
      onClear={clearable && value ? () => onChange('') : undefined}
    >
      <Calendar
        value={day}
        min={min?.slice(0, 10)}
        max={max}
        menus={dateOnly}
        onPick={(picked) => {
          setDay(picked)
          if (dateOnly) panel.current?.hidePopover()
        }}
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
