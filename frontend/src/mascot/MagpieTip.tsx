import { useId } from 'react'
import markImage from './rig/magpie-mark.png'
import { MARK_RATIO } from './rig/mark.ts'

// A scene for the round empty-state stage: the bottom VIEW × VIEW square is the disc, and the
// scene grows TOP units above it. The head mark sits in the disc, cropped by its round edge; the
// flat sun bulb, centred on the disc, sits over its crown and rises past the disc's top, out of the stage.
const VIEW = 28
const TOP = 8
const R = VIEW / 2 // the disc
const C = R + 2 // the head leans right so the beak stays on the stage; the bulb stays centred on the disc
const HEAD_H = 18
const HEAD_W = HEAD_H * MARK_RATIO
const HEAD_Y = 10.5
const CROWN_X = 0.62 // the head disc's centre, as a share of the mark's width (the beak takes the rest)
const INK = '#16161a' // the mark's own black
const BULB = { cx: R, cy: 0.5, r: 5.2 }
const NECK = BULB.cy + BULB.r - 0.4 // where the bulb's glass meets its collar

// Short glow rays fanning out around the bulb (degrees, 0 = right, clockwise).
const RAYS = [-160, -125, -55, -20]
  .map((deg) => {
    const a = (deg * Math.PI) / 180
    const p = (r: number) => `${(BULB.cx + r * Math.cos(a)).toFixed(2)} ${(BULB.cy + r * Math.sin(a)).toFixed(2)}`
    return `M${p(BULB.r + 1.6)} ${p(BULB.r + 3.4)}`
  })
  .join('')

/** Small static magpie for hints and "did you know" notes: a lit bulb over the head, rising out of its round stage. */
export default function MagpieTip({ size = 28, className = '' }: { size?: number; className?: string }) {
  const clip = useId()
  return (
    <svg
      className={`magpie magpie-tip ${className}`}
      viewBox={`0 ${-TOP} ${VIEW} ${VIEW + TOP}`}
      width={size}
      height={(size * (VIEW + TOP)) / VIEW}
      aria-hidden="true"
    >
      <clipPath id={clip}>
        <circle cx={R} cy={R} r={R} />
      </clipPath>
      <image
        href={markImage}
        x={C - HEAD_W * CROWN_X}
        y={HEAD_Y}
        width={HEAD_W}
        height={HEAD_H}
        clipPath={`url(#${clip})`}
      />
      <path d={RAYS} stroke="var(--sun)" strokeWidth={1.3} strokeLinecap="round" />
      <g fill="var(--sun)">
        <circle cx={BULB.cx} cy={BULB.cy} r={BULB.r} />
        <path d={`M${BULB.cx - 2.9} ${NECK}H${BULB.cx + 2.9}L${BULB.cx + 1.9} ${NECK + 1.5}H${BULB.cx - 1.9}Z`} />
      </g>
      <circle cx={BULB.cx - 1.8} cy={BULB.cy - 1.8} r={1.2} fill="#fff" />
      <rect x={BULB.cx - 2} y={NECK + 1.4} width={4} height={2.1} rx={0.7} fill={INK} />
    </svg>
  )
}
