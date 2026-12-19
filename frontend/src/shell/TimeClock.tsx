import { type CSSProperties, type KeyboardEvent, type PointerEvent, useState } from 'react'
import './timeClock.css'

/** The user's locale tells the time with AM and PM. */
const HOUR12 = new Intl.DateTimeFormat(undefined, { hour: 'numeric' }).resolvedOptions().hour12 ?? false

const pad = (n: number) => String(n).padStart(2, '0')

/** The hour at a place of the dial (0 at the top, 11 before it) that interviews are held at: 8 to 19. */
const dayHour = (place: number) => (place < 8 ? place + 12 : place)

type Mark = { label: string; value: number; place: number; inner?: boolean }
const PLACES = Array.from({ length: 12 }, (_, place) => place)
/** Daytime hours on the large ring, where a watch has them; the night ones inside it. */
const HOURS: Mark[] = HOUR12
  ? PLACES.map((place) => ({ label: String(place || 12), value: place, place }))
  : PLACES.flatMap((place) => [
      { label: pad(dayHour(place)), value: dayHour(place), place },
      { label: pad((dayHour(place) + 12) % 24), value: (dayHour(place) + 12) % 24, place, inner: true },
    ])
const MINUTES: Mark[] = PLACES.map((place) => ({ label: pad(place * 5), value: place * 5, place }))

type Props = {
  /** `HH:MM`, empty while there is none. */
  value: string
  onChange: (value: string) => void
  /** The time is complete: the minutes were picked, or Enter pressed. */
  onDone: () => void
}

/** A time set on a clock face, first the hour, then the minutes: by a click or by dragging the
 * hand. The digits above it can be typed over, which is also how it works by keyboard. */
export default function TimeClock({ value, onChange, onDone }: Props) {
  const [hand, setHand] = useState<'hour' | 'minute'>('hour')
  // The digits being typed, as they are.
  const [typed, setTyped] = useState<string | null>(null)
  const hour = value ? Number(value.slice(0, 2)) : null
  const minute = value ? Number(value.slice(3)) : null

  const set = (h: number, m: number) => onChange(`${pad(h)}:${pad(m)}`)
  /** 1 to 12 as an hour of the day: in the half that is set, else the one interviews are held in. */
  const fromHour12 = (h: number) => (hour === null ? dayHour(h % 12) : (h % 12) + (hour >= 12 ? 12 : 0))

  const turn = (e: PointerEvent<HTMLDivElement>) => {
    const face = e.currentTarget.getBoundingClientRect()
    const x = e.clientX - face.left - face.width / 2
    const y = e.clientY - face.top - face.height / 2
    const place = (Math.round((Math.atan2(x, -y) / (2 * Math.PI)) * 12) + 12) % 12
    if (hand === 'minute') return set(hour ?? 0, place * 5)
    const inner = !HOUR12 && Math.hypot(x, y) < face.width * 0.33
    set(HOUR12 ? fromHour12(place) : (dayHour(place) + (inner ? 12 : 0)) % 24, minute ?? 0)
  }

  const type = (input: HTMLInputElement) => {
    const digits = input.value.replace(/\D/g, '').slice(0, 2)
    const n = Number(digits)
    setTyped(digits)
    if (!digits) return
    if (hand === 'minute') {
      if (hour !== null && n < 60) set(hour, n)
    } else if (HOUR12 ? n >= 1 && n <= 12 : n < 24) {
      set(HOUR12 ? fromHour12(n) : n, minute ?? 0)
      // No second digit can follow.
      if (digits.length === 2 || n > (HOUR12 ? 1 : 2)) input.parentElement?.querySelector<HTMLInputElement>('input:last-of-type')?.focus()
    }
  }

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== 'Enter') return
    // Being done may move the focus to a button, which this key would otherwise press.
    e.preventDefault()
    if (value) onDone()
  }

  const field = (which: typeof hand, label: string, n: number | null) => ({
    type: 'text',
    inputMode: 'numeric' as const,
    autoComplete: 'off',
    className: hand === which ? 'active' : '',
    placeholder: '––',
    'aria-label': label,
    value: hand === which && typed !== null ? typed : n === null ? '' : pad(n),
    onFocus: (e: { currentTarget: HTMLInputElement }) => {
      setHand(which)
      setTyped(null)
      e.currentTarget.select()
    },
    onBlur: () => setTyped(null),
    onChange: (e: { target: HTMLInputElement }) => type(e.target),
    onKeyDown,
  })

  const marks = hand === 'hour' ? HOURS : MINUTES
  const at = hand === 'minute' ? minute : HOUR12 && hour !== null ? hour % 12 : hour
  const mark = marks.find((m) => m.value === at)
  // Typed minutes may fall between two marks.
  const place = mark?.place ?? (at === null ? null : at / 5)

  return (
    <div className="clock">
      <div className="clock-digits">
        <input {...field('hour', 'Hour', hour !== null && HOUR12 ? hour % 12 || 12 : hour)} />
        <span aria-hidden="true">:</span>
        <input {...field('minute', 'Minutes', minute)} readOnly={hour === null} />
        {HOUR12 && (
          <button
            type="button"
            aria-label={`${hour !== null && hour < 12 ? 'AM' : 'PM'}: switch`}
            disabled={hour === null}
            onClick={() => hour !== null && set((hour + 12) % 24, minute ?? 0)}
          >
            {hour !== null && hour < 12 ? 'AM' : 'PM'}
          </button>
        )}
      </div>
      {/* For pointers only: the digits above say and do the same. */}
      <div
        className="clock-face"
        aria-hidden="true"
        // Keeps the focus, and with it what is selected in the digits, where it is.
        onMouseDown={(e) => e.preventDefault()}
        onPointerDown={(e) => {
          if (e.button !== 0) return
          e.currentTarget.setPointerCapture(e.pointerId)
          setTyped(null)
          turn(e)
        }}
        onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && turn(e)}
        onPointerUp={(e) => {
          if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
          if (hand === 'hour') setHand('minute')
          else onDone()
        }}
      >
        {place !== null && (
          <span
            className={`clock-hand${mark?.inner ? ' inner' : ''}`}
            style={{ '--turn': `${place / 12}turn` } as CSSProperties}
          />
        )}
        {marks.map((m) => (
          <span
            key={`${hand}${m.value}`}
            className={`clock-mark${m.inner ? ' inner' : ''}${m === mark ? ' picked' : ''}`}
            style={{ '--turn': `${m.place / 12}turn` } as CSSProperties}
          >
            {m.label}
          </span>
        ))}
      </div>
    </div>
  )
}
