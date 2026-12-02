/** The scrape source in the swipe card's corner, as the card's sender: a small postage stamp
 * (perforated edge) with "FROM:" overlapping it and the source name beside it. */
export default function SourcePostmark({ source }: { source: string }) {
  return (
    <span className="swipe-postmark" title={`Found on ${source}`}>
      <span className="postmark-stamp" aria-hidden="true" />
      <span className="postmark-from">
        <span className="postmark-label">From:</span>
        <span className="postmark-source">{source}</span>
      </span>
    </span>
  )
}
