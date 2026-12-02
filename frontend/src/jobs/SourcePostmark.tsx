import { Send } from 'lucide-react'

/** The scrape source in the swipe card's corner, as the card's sender: a small postage stamp
 * (perforated edge, cancellation waves across it) followed by "Sent via <source>". */
export default function SourcePostmark({ source }: { source: string }) {
  return (
    <span className="swipe-postmark" title={`Found on ${source}`}>
      <span className="postmark-stamp" aria-hidden="true">
        <Send size={14} />
        <svg className="postmark-waves" viewBox="0 0 30 16" width="30" height="16">
          {[3, 8, 13].map((y) => (
            <path key={y} d={`M1 ${y} q3.5 -2.5 7 0 t7 0 t7 0 t7 0`} />
          ))}
        </svg>
      </span>
      <span className="postmark-from">
        <span className="postmark-label">Sent via</span>
        <span className="postmark-source">{source}</span>
      </span>
    </span>
  )
}
