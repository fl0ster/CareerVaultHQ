import { useSyncExternalStore } from 'react'

/**
 * The few top-level paths, kept without a router library (the bundle stays light for the Pi).
 * Inside the app, pages still live in the hash (`/app#/jobs`, see shell/nav.ts).
 */
export const LANDING = '/'
export const ABOUT = '/about'
export const LOGIN = '/login'
export const SIGNUP = '/signup'
export const APP = '/app'
/** The admin console of the managed service (administrators only). */
export const ADMIN = '/admin'

const CHANGE = 'pica:pathchange'

function subscribe(onChange: () => void) {
  window.addEventListener('popstate', onChange)
  window.addEventListener(CHANGE, onChange)
  return () => {
    window.removeEventListener('popstate', onChange)
    window.removeEventListener(CHANGE, onChange)
  }
}

/** The current path, without a trailing slash (`/app/` reads as `/app`). */
const currentPath = () => window.location.pathname.replace(/(.)\/+$/, '$1')

export function usePath(): string {
  return useSyncExternalStore(subscribe, currentPath)
}

/** Open `to` (a path, optionally with a hash): a new history entry, or with `replace` in place of this one. */
export function go(to: string, { replace = false } = {}): void {
  if (replace) window.history.replaceState(null, '', to)
  else window.history.pushState(null, '', to)
  window.dispatchEvent(new Event(CHANGE))
}
