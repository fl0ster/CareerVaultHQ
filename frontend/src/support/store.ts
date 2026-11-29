import { createStore, useStore } from '../shell/store.ts'

const KEY = 'cv-support-unlocked'
/** Lets the confetti of the acceptance play before the popup covers it. */
const AFTER_ACCEPT_MS = 1400

function readUnlocked(): boolean {
  try {
    return window.localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

type Support = {
  /** The first offer has been accepted: the menu offers "Buy me a coffee" from now on. */
  unlocked: boolean
  /** Why the popup is open, or null while it is closed. */
  open: 'accepted' | 'menu' | null
}

const store = createStore<Support>({ unlocked: readUnlocked(), open: null })

export const useSupport = () => useStore(store)

export const openSupport = () => store.set((s) => ({ ...s, open: 'menu' }))
export const closeSupport = () => store.set((s) => ({ ...s, open: null }))

/** Called after an offer is accepted: the very first time, asks for support once. */
export function noteOfferAccepted() {
  if (store.get().unlocked) return
  try {
    window.localStorage.setItem(KEY, '1')
  } catch {
    // Storage unavailable: unlocked for this session only.
  }
  store.set((s) => ({ ...s, unlocked: true }))
  window.setTimeout(() => store.set((s) => ({ ...s, open: s.open ?? 'accepted' })), AFTER_ACCEPT_MS)
}
