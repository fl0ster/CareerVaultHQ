import Magpie from './Magpie.tsx'

/**
 * A page or detail is loading for the first time (nothing cached yet): the `waiting` magpie
 * watches the sun and moon pass on its yellow `stage-warn` sky, centred, with no text or card.
 * It fades in after a short delay, so a quick load never flashes it. Refetches of data
 * already on screen don't use it.
 */
export default function LoadingState({ className = '' }: { className?: string }) {
  return (
    <div className={`loading-state ${className}`} role="status" aria-label="Loading">
      <span className="loading-stage" aria-hidden="true">
        <Magpie mood="waiting" size={64} />
      </span>
    </div>
  )
}
