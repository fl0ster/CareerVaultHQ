import markImage from './rig/magpie-mark.png'
import { MARK_RATIO } from './rig/mark.ts'

// A square scene sized to the round empty-state stage: the head mark sits low (its chin
// falls off the stage) so a flat sun bulb fits straight above its crown.
const VIEW = 28
const C = VIEW / 2 + 1.5 // the scene leans right so the beak stays on the stage
const HEAD_H = 18
const HEAD_W = HEAD_H * MARK_RATIO
const CROWN_X = 0.62 // the head disc's centre, as a share of the mark's width (the beak takes the rest)
const INK = '#16161a' // the mark's own black
const BULB = { cy: 6, r: 4.6 }

// Short glow rays fanning out around the bulb (degrees, 0 = right, clockwise).
const RAYS = [-160, -125, -55, -20]
  .map((deg) => {
    const a = (deg * Math.PI) / 180
    const p = (r: number) => `${(C + r * Math.cos(a)).toFixed(2)} ${(BULB.cy + r * Math.sin(a)).toFixed(2)}`
    return `M${p(BULB.r + 1.4)} ${p(BULB.r + 3)}`
  })
  .join('')

/** Small static magpie for hints and "did you know" notes: a lit bulb over the head. Fills a round stage. */
export default function MagpieTip({ size = 28, className = '' }: { size?: number; className?: string }) {
  return (
    <svg
      className={`magpie magpie-tip ${className}`}
      viewBox={`0 0 ${VIEW} ${VIEW}`}
      width={size}
      height={size}
      aria-hidden="true"
    >
      <image href={markImage} x={C - HEAD_W * CROWN_X} y={13} width={HEAD_W} height={HEAD_H} />
      <path d={RAYS} stroke="var(--sun)" strokeWidth={1.3} strokeLinecap="round" />
      <g fill="var(--sun)">
        <circle cx={C} cy={BULB.cy} r={BULB.r} />
        <path d={`M${C - 2.6} 9.4H${C + 2.6}L${C + 1.7} 10.8H${C - 1.7}Z`} />
      </g>
      <circle cx={C - 1.6} cy={BULB.cy - 1.6} r={1.1} fill="#fff" />
      <rect x={C - 1.8} y={10.5} width={3.6} height={2} rx={0.7} fill={INK} />
    </svg>
  )
}
