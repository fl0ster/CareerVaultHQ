import type { CSSProperties } from 'react'

type Base = {
  min: number
  max: number
  step: number
  /** Turns a value into the text a screen reader announces. */
  valueText: (v: number) => string
}

/** Snaps to the step and drops float noise (0.1 + 0.2 and friends). */
const snap = (v: number, step: number) => Number((Math.round(v / step) * step).toFixed(4))

function pct(v: number, { min, max }: Base) {
  return `${((v - min) / (max - min)) * 100}%`
}

function DefaultMarks({ marks, base }: { marks: number[]; base: Base }) {
  return (
    <>
      {[...new Set(marks)].map((m) => (
        <span key={m} className="cs-default-mark" style={{ left: pct(m, base) }} title={`Default: ${base.valueText(m)}`} />
      ))}
    </>
  )
}

/** One value on a track filled from the start. */
export function Slider({
  value,
  onChange,
  defaultValue,
  label,
  ...base
}: Base & { value: number; onChange: (v: number) => void; defaultValue: number; label: string }) {
  return (
    <div className="cs-slider" style={{ '--hi': pct(value, base) } as CSSProperties}>
      <div className="cs-rail">
        <span className="cs-fill cs-fill-start" />
        <DefaultMarks marks={[defaultValue]} base={base} />
      </div>
      <input
        type="range"
        min={base.min}
        max={base.max}
        step={base.step}
        value={value}
        aria-label={label}
        aria-valuetext={base.valueText(value)}
        onChange={(e) => onChange(snap(Number(e.target.value), base.step))}
      />
    </div>
  )
}

/** Two values on one track whose handles cannot cross: `lo <= hi` always holds.
 * `span` fills between the handles; `zones` colours below, between and above them. */
export function DualSlider({
  value: [lo, hi],
  onChange,
  defaults,
  labels,
  variant = 'span',
  ...base
}: Base & {
  value: [number, number]
  onChange: (v: [number, number]) => void
  defaults: [number, number]
  labels: [string, string]
  variant?: 'span' | 'zones'
}) {
  // When the handles meet, keep on top the one that still has room to move.
  const loOnTop = lo === hi && lo > (base.min + base.max) / 2
  const style = { '--lo': pct(lo, base), '--hi': pct(hi, base) } as CSSProperties
  return (
    <div className={`cs-slider cs-dual cs-${variant}`} style={style}>
      <div className="cs-rail">
        {variant === 'zones' ? (
          <>
            <span className="cs-fill cs-zone-low" />
            <span className="cs-fill cs-zone-mid" />
            <span className="cs-fill cs-zone-high" />
          </>
        ) : (
          <span className="cs-fill cs-fill-span" />
        )}
        <DefaultMarks marks={defaults} base={base} />
      </div>
      <input
        type="range"
        min={base.min}
        max={base.max}
        step={base.step}
        value={lo}
        aria-label={labels[0]}
        aria-valuetext={base.valueText(lo)}
        style={loOnTop ? { zIndex: 3 } : undefined}
        onChange={(e) => onChange([Math.min(snap(Number(e.target.value), base.step), hi), hi])}
      />
      <input
        type="range"
        min={base.min}
        max={base.max}
        step={base.step}
        value={hi}
        aria-label={labels[1]}
        aria-valuetext={base.valueText(hi)}
        onChange={(e) => onChange([lo, Math.max(snap(Number(e.target.value), base.step), lo)])}
      />
    </div>
  )
}
