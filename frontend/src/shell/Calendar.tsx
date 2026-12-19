import { DayPicker } from 'react-day-picker'
import 'react-day-picker/style.css'
import { toLocalInput } from '../applications/api.ts'
import './calendar.css'

const names = (options: Intl.DateTimeFormatOptions) => (date: Date) => date.toLocaleDateString(undefined, options)
const formatMonth = names({ month: 'long', year: 'numeric' })
const formatWeekday = names({ weekday: 'short' })

type Props = {
  /** The picked day, `YYYY-MM-DD`; empty while none is. */
  value: string
  onPick: (day: string) => void
  /** Earliest and latest day that can be picked. */
  min?: string
  max?: string
  /** The month and year can be picked from menus too, for a day that may be years away. */
  menus?: boolean
}

/** A month of days to pick one from. */
export default function Calendar({ value, onPick, min, max, menus = false }: Props) {
  const picked = value ? new Date(`${value}T00:00`) : undefined
  const first = min ? new Date(`${min}T00:00`) : undefined
  const last = max ? new Date(`${max}T00:00`) : undefined

  return (
    <div className="calendar">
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
        disabled={[...(first ? [{ before: first }] : []), ...(last ? [{ after: last }] : [])]}
        {...(menus && {
          captionLayout: 'dropdown',
          reverseYears: true,
          startMonth: first ?? new Date('1950-01-01T00:00'),
          endMonth: last ?? new Date(new Date().getFullYear() + 10, 11),
        })}
        onSelect={(date) => onPick(toLocalInput(date).slice(0, 10))}
        formatters={{ formatCaption: formatMonth, formatWeekdayName: formatWeekday }}
      />
    </div>
  )
}
