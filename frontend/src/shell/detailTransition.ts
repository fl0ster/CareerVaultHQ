import { flushSync } from 'react-dom'
import type { Route } from './nav.ts'

/** Opening a list's item (`enter`) or going back to the list (`leave`). */
type Direction = 'enter' | 'leave'

const directionOf = (from: Route, to: Route): Direction | null => {
  if (from.page !== to.page) return null
  if (from.detail === null && to.detail !== null) return 'enter'
  if (from.detail !== null && to.detail === null) return 'leave'
  return null
}

let running = 0

/**
 * Applies a route change, animating list ⇄ detail with a view transition (shell.css,
 * `data-detail-transition`): the list fades out drifting a little left while the detail arrives,
 * fading in and sliding a little from the right; going back plays it in reverse. Other route
 * changes, browsers without view transitions and reduced motion switch instantly.
 */
export function changeRoute(from: Route, to: Route, update: () => void) {
  const direction = directionOf(from, to)
  if (!direction || !document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return update()
  }
  const root = document.documentElement
  const id = ++running
  root.dataset.detailTransition = direction
  const transition = document.startViewTransition(() => flushSync(update))
  // A newer transition (or a theme switch) may have taken over; only the last one clears the mark.
  void transition.finished.finally(() => {
    if (id === running) delete root.dataset.detailTransition
  })
}
