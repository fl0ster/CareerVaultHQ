import type { ReactNode } from 'react'
import Magpie from './Magpie.tsx'
import './mascot.css'

type Props = {
  /** What the bird says. In `bare` mode phrasing content only: it renders as spans. */
  children: ReactNode
  /** A small line over the text naming the speaker ("Pica recommends"). */
  label?: string
  /** A smaller bird and bubble, for a one-line remark. */
  compact?: boolean
  /** No bubble of its own: the container (an ink popup) already is one. */
  bare?: boolean
  className?: string
}

/**
 * Pica speaks: advice and remarks written by the AI, said by the magpie. A still bust, cropped by its
 * disc, that faces right, toward its words; everywhere else the bird faces left. Only for text addressed to the user, never for
 * copy in the user's own voice (a CV text) or for errors. Rules: design/mascot-brand-guide.md.
 */
export default function MagpieSays({ children, label, compact = false, bare = false, className = '' }: Props) {
  const Tag = bare ? 'span' : 'div'
  return (
    <Tag className={`magpie-says${compact ? ' compact' : ''}${bare ? ' bare' : ''} ${className}`}>
      <span className="magpie-says-stage" aria-hidden="true">
        <Magpie mood="idle" still size={compact ? 50 : 72} />
      </span>
      <Tag className="magpie-says-bubble">
        {label && <span className="magpie-says-label">{label}</span>}
        {children}
      </Tag>
    </Tag>
  )
}
