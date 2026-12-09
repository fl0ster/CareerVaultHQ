import markImage from './rig/magpie-mark.png'
import { MARK_RATIO } from './rig/mark.ts'

// The head mark sits bottom left; a lit sun bulb with an "i" glows over its crown.
const VIEW_W = 40
const VIEW_H = 32
const HEAD_H = 19
const INK = '#16161a' // the mark's own black

/** Small static magpie for hints and "did you know" notes: the head mark with a lit "i" bulb. */
export default function MagpieTip({ size = 20, className = '' }: { size?: number; className?: string }) {
  return (
    <svg
      className={`magpie magpie-tip ${className}`}
      viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
      width={Math.round((size * VIEW_W) / VIEW_H)}
      height={size}
      aria-hidden="true"
    >
      <image href={markImage} x={0} y={VIEW_H - HEAD_H} width={HEAD_H * MARK_RATIO} height={HEAD_H} />
      <g stroke={INK} strokeWidth={2} strokeLinecap="round">
        <circle cx={31} cy={9.6} r={7.2} fill="var(--sun)" />
        <path d="M28.6 19.6H33.4M29.4 22.2H32.6" />
        <path d="M31 5.9V6M31 9V13.2" strokeWidth={2.4} />
      </g>
    </svg>
  )
}
