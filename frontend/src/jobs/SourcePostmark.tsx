import { Send } from 'lucide-react'
import { useId } from 'react'

const R = 23
/** Ring circumference: the curved text is stretched to fill it exactly, whatever its length. */
const RING = 2 * Math.PI * R

/** The scrape source as a postmark in the swipe card's corner: who "sent" the card. A faint
 * round stamp with the source curved around its ring and wavy cancellation lines. */
export default function SourcePostmark({ source }: { source: string }) {
  const path = useId()
  return (
    <span className="swipe-postmark" title={`Found on ${source}`} aria-label={`Source: ${source}`} role="img">
      <svg viewBox="0 0 100 64" width="100" height="64" aria-hidden="true">
        <g className="postmark-waves">
          {[20, 28, 36, 44].map((y) => (
            <path key={y} d={`M58 ${y} q6 -4 12 0 t12 0 t12 0`} />
          ))}
        </g>
        <circle className="postmark-ring" cx="32" cy="32" r="30" />
        <circle className="postmark-ring inner" cx="32" cy="32" r="17" />
        <path id={path} d={`M32 ${32 - R} a${R} ${R} 0 1 1 -0.01 0`} fill="none" />
        <text className="postmark-text">
          <textPath href={`#${path}`} textLength={RING - 2} lengthAdjust="spacingAndGlyphs">
            {`SENT VIA · ${source.toUpperCase()} ·`}
          </textPath>
        </text>
      </svg>
      <Send className="postmark-icon" size={13} aria-hidden="true" />
    </span>
  )
}
