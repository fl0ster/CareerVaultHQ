import type { ReactNode } from 'react'
import Magpie from './Magpie.tsx'
import MagpieTip from './MagpieTip.tsx'

type Props = {
  children: ReactNode
  /**
   * `page`: an empty list or page, with the whole magpie on its stage disc, off on a beach day (the `weekend` mood).
   * `inline`: a small empty widget, chart or list end: a still `weekend` bird, cropped to its head and shirt, in front of the line.
   * `tip`: like `inline`, but the line tells the user something ("this fills in once…"): the head mark with a lit bulb.
   */
  variant?: 'page' | 'inline' | 'tip'
  className?: string
}

/** Nothing here yet: the magpie keeps the empty spot company. Only for genuinely empty collections. */
export default function EmptyState({ children, variant = 'page', className = '' }: Props) {
  if (variant !== 'page') {
    return (
      <p className={`empty-state inline ${variant} ${className}`}>
        <span className="empty-stage" aria-hidden="true">
          {variant === 'tip' ? <MagpieTip /> : <Magpie mood="weekend" still size={48} />}
        </span>
        <span>{children}</span>
      </p>
    )
  }
  return (
    <div className={`empty-state ${className}`}>
      <span className="empty-stage" aria-hidden="true">
        <Magpie mood="weekend" size={64} />
      </span>
      <p>{children}</p>
    </div>
  )
}
