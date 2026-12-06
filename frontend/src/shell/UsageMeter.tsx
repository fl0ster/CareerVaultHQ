import './usage-meter.css'

type Props = {
  label: string
  value: number
  max: number
  /** The value as read out, e.g. `38 of 150` or `$1.20 of $3.50`. */
  text: string
  /** Used up: the fill turns sun yellow. */
  full?: boolean
}

/** How much of a limit is used: a label, the value, and a bar. */
export default function UsageMeter({ label, value, max, text, full = false }: Props) {
  const ratio = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0
  return (
    <div className={full ? 'usage-meter full' : 'usage-meter'}>
      <div className="usage-meter-head">
        <span>{label}</span>
        <span className="usage-meter-value">{text}</span>
      </div>
      <span
        className="usage-meter-track"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={max}
        aria-valuenow={Math.min(value, max)}
        aria-label={`${label}: ${text}`}
      >
        <span className="usage-meter-fill" style={{ width: `${ratio * 100}%` }} />
      </span>
    </div>
  )
}
