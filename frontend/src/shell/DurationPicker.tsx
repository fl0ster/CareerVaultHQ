import { type ChangeEvent, type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from 'react'
import { Clock } from 'lucide-react'
import { formatDuration } from '../applications/api.ts'
import Picker from './Picker.tsx'
import './durationPicker.css'

/** The ruler's length and its steps, in minutes. Longer durations can be typed. */
const RULER = 240
const STEP = 15
/** The longest duration the API takes. */
const LONGEST = 24 * 60

const MARKS = Array.from({ length: RULER / STEP }, (_, i) => (i + 1) * STEP)
const along = (minutes: number) => `${(Math.min(minutes, RULER) / RULER) * 100}%`

type Props = {
  /** In minutes. */
  value: number | null
  /** Called once, when the panel closes on a changed duration; with `null` when it was cleared. */
  onChange: (minutes: number | null) => void
  label: string
}

/** A duration as underlined text, which opens a ruler with a block as long as it lasts. Letting go
 * of the block, Done or a click outside applies it; Cancel and Escape don't. */
export default function DurationPicker({ value, onChange, label }: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const [minutes, setMinutes] = useState(value)
  return (
    <Picker
      panel={panel}
      icon={<Clock size={14} aria-hidden="true" />}
      text={formatDuration(value) || 'Add duration'}
      label={label}
      panelClass="duration-panel"
      onOpen={() => setMinutes(value)}
      onApply={() => {
        if (minutes !== value) onChange(minutes)
      }}
      clearLabel="Clear"
      onClear={value ? () => onChange(null) : undefined}
    >
      <Ruler value={minutes} onChange={setMinutes} onDone={() => panel.current?.hidePopover()} />
    </Picker>
  )
}

function Ruler({
  value,
  onChange,
  onDone,
}: {
  value: number | null
  onChange: (minutes: number | null) => void
  /** The duration is complete: the block was let go of, or Enter pressed. */
  onDone: () => void
}) {
  const ruler = useRef<HTMLDivElement>(null)
  // The digits being typed, as they are, and the hours they started from: 90 minutes typed
  // become 1 h 30 min once the field is left.
  const [typed, setTyped] = useState<{ unit: 'h' | 'min'; text: string; hours: number } | null>(null)
  const total = value ?? 0
  const hours = typed?.hours ?? Math.floor(total / 60)

  // Not a field, which would bring up the keyboard on phones.
  useEffect(() => ruler.current?.focus({ preventScroll: true }), [])

  const set = (minutes: number) => onChange(Math.min(minutes, LONGEST) || null)

  const stretch = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const steps = Math.round((((e.clientX - box.left) / box.width) * RULER) / STEP)
    set(Math.max(STEP, Math.min(steps * STEP, RULER)))
  }

  const onEnter = (e: KeyboardEvent) => {
    if (e.key !== 'Enter') return
    // Closing moves the focus to the text, which this key would otherwise press.
    e.preventDefault()
    onDone()
  }

  const onArrow = (e: KeyboardEvent) => {
    const up = e.key === 'ArrowRight' || e.key === 'ArrowUp'
    if (!up && e.key !== 'ArrowLeft' && e.key !== 'ArrowDown') return onEnter(e)
    e.preventDefault()
    set(Math.max(STEP, (up ? Math.floor(total / STEP) + 1 : Math.ceil(total / STEP) - 1) * STEP))
  }

  const field = (unit: 'h' | 'min', label: string, n: number) => ({
    type: 'text',
    inputMode: 'numeric' as const,
    autoComplete: 'off',
    placeholder: '0',
    'aria-label': label,
    value: typed?.unit === unit ? typed.text : n || '',
    onFocus: (e: { currentTarget: HTMLInputElement }) => e.currentTarget.select(),
    onBlur: () => setTyped(null),
    onChange: (e: ChangeEvent<HTMLInputElement>) => {
      const text = e.target.value.replace(/\D/g, '').slice(0, unit === 'h' ? 2 : 3)
      setTyped({ unit, text, hours })
      set(unit === 'h' ? Number(text) * 60 + (total % 60) : hours * 60 + Number(text))
    },
    onKeyDown: onEnter,
  })

  return (
    <>
      <div className="duration-digits">
        <input {...field('h', 'Hours', hours)} />
        <span aria-hidden="true">h</span>
        <input {...field('min', 'Minutes', total % 60)} />
        <span aria-hidden="true">min</span>
      </div>
      <div
        ref={ruler}
        className="duration-ruler"
        role="slider"
        tabIndex={0}
        aria-label="Duration"
        aria-valuemin={0}
        aria-valuemax={LONGEST}
        aria-valuenow={total}
        aria-valuetext={formatDuration(value) || 'Not set'}
        onKeyDown={onArrow}
        onPointerDown={(e) => {
          if (e.button !== 0) return
          e.currentTarget.setPointerCapture(e.pointerId)
          stretch(e)
        }}
        onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && stretch(e)}
        onPointerUp={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && onDone()}
      >
        <div className="duration-track">
          {value ? (
            <span className={`duration-block${value > RULER ? ' beyond' : ''}`} style={{ width: along(value) }} />
          ) : (
            <span className="picker-hint">Drag to set how long it takes</span>
          )}
        </div>
        {MARKS.map((m) => (
          <span
            key={m}
            className={`duration-mark${m % 60 === 0 ? ' hour' : m % 30 === 0 ? ' half' : ''}`}
            style={{ left: along(m) }}
            aria-hidden="true"
          >
            {m % 60 === 0 ? `${m / 60} h` : m % 30 === 0 ? '30' : ''}
          </span>
        ))}
      </div>
    </>
  )
}
