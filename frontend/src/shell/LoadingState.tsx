import './skeleton.css'

/**
 * A page or detail is loading for the first time (nothing cached yet): grey skeleton blocks in
 * the shape of what's coming, like the dashboard's skeleton tiles, with a slow shimmer. `list`
 * sketches a list of rows, `detail` a heading over a couple of panels. It fades in after a short
 * delay, so a quick load never flashes it. Refetches of data already on screen don't use it.
 */
export default function LoadingState({ variant = 'list' }: { variant?: 'list' | 'detail' }) {
  return (
    <div className={`loading-state loading-state--${variant}`} role="status" aria-label="Loading">
      {variant === 'list' ? (
        <>
          <span className="skeleton skeleton--bar" />
          {Array.from({ length: 5 }, (_, i) => (
            <span key={i} className="skeleton skeleton--row" />
          ))}
        </>
      ) : (
        <>
          <span className="skeleton skeleton--title" />
          <span className="skeleton skeleton--line" />
          <span className="skeleton skeleton--panel" />
          <span className="skeleton skeleton--panel skeleton--short" />
        </>
      )}
    </div>
  )
}
