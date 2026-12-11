import type { ReactNode } from 'react'
import Magpie from './Magpie.tsx'

type Props = {
  /** The line under the bird; defaults to "Loading…". */
  children?: ReactNode
  className?: string
}

/**
 * A page or detail is loading for the first time (nothing cached yet): the `waiting` magpie
 * watches the sun and moon pass on its stage disc. It fades in after a short delay, so a
 * quick load never flashes it. Refetches of data already on screen don't use it.
 */
export default function LoadingState({ children = 'Loading…', className = '' }: Props) {
  return (
    <div className={`loading-state ${className}`} role="status" aria-live="polite">
      <span className="loading-stage" aria-hidden="true">
        <Magpie mood="waiting" size={64} />
      </span>
      <p>{children}</p>
    </div>
  )
}
