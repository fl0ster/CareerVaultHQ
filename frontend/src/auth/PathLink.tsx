import { type AnchorHTMLAttributes, useEffect } from 'react'
import { go } from './path.ts'

/** Moves to `to` in place of the current entry, so Back skips it. */
export function Redirect({ to }: { to: string }) {
  useEffect(() => go(to, { replace: true }), [to])
  return null
}

/** A link to one of the top-level paths that switches in place; the real href still opens a new tab. */
export function PathLink({ to, onClick, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) {
  return (
    <a
      {...props}
      href={to}
      onClick={(e) => {
        onClick?.(e)
        if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
        e.preventDefault()
        go(to)
      }}
    />
  )
}
