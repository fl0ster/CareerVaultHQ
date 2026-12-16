import { flushSync } from 'react-dom'
import type { Route } from './nav.ts'

/** Whether a view transition can run: supported, and the user hasn't asked for reduced motion. */
export function canTransition() {
  return !!document.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

type Kind = 'enter' | 'leave'

function kindOf(prev: Route, next: Route): Kind | null {
  if (prev.page !== next.page) return null
  if (prev.detail === null && next.detail !== null) return 'enter'
  if (prev.detail !== null && next.detail === null) return 'leave'
  return null
}

/** The title of the list row (or card) for `id`, if it is on screen. */
function rowTitle(id: string): HTMLElement | null {
  for (const row of document.querySelectorAll<HTMLElement>(`[data-vt="${CSS.escape(id)}"]`)) {
    const title = row.querySelector<HTMLElement>('.item-title')
    if (title && title.getClientRects().length > 0) return title
  }
  return null
}

/**
 * Applies a route change. Opening a detail from its list pushes the content forward and glides
 * the row's title into the detail heading (`.vt-title`); going back reverses both (index.css,
 * `detail-enter` / `detail-leave`). Other changes, and reduced motion, are instant.
 */
export function transitionRoute(prev: Route, next: Route, apply: () => void) {
  const kind = kindOf(prev, next)
  if (!kind || !canTransition()) return apply()

  const root = document.documentElement
  const named: HTMLElement[] = []
  const name = (el: HTMLElement | null) => {
    if (!el) return
    el.style.viewTransitionName = 'detail-title'
    named.push(el)
  }

  // The row title takes the shared name in the list's snapshot: the old one when entering,
  // the new one (once the list is back) when leaving.
  if (kind === 'enter') name(rowTitle(next.detail!))
  root.classList.add(`detail-${kind}`)
  const transition = document.startViewTransition(() => {
    flushSync(apply)
    if (kind === 'leave') name(rowTitle(prev.detail!))
  })
  void transition.finished.finally(() => {
    root.classList.remove(`detail-${kind}`)
    for (const el of named) el.style.viewTransitionName = ''
  })
}
