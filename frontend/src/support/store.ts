import { createStore, useStore } from '../shell/store.ts'

/** Lets the confetti of the acceptance play before the popup covers it. */
const AFTER_ACCEPT_MS = 1400

type Support = {
  /** An offer has been accepted (kept on the server): the menu offers "Buy me a coffee". */
  unlocked: boolean
  /** Why the popup is open, or null while it is closed. */
  open: 'accepted' | 'menu' | null
}

const store = createStore<Support>({ unlocked: false, open: null })

export const useSupport = () => useStore(store)

export const openSupport = () => store.set((s) => ({ ...s, open: 'menu' }))
export const closeSupport = () => store.set((s) => ({ ...s, open: null }))

/** Reads whether the menu should offer support; called once when the app starts. */
export async function loadSupport() {
  try {
    const res = await fetch('/api/support')
    if (!res.ok) return
    const { unlocked } = (await res.json()) as { unlocked: boolean }
    if (unlocked) store.set((s) => ({ ...s, unlocked }))
  } catch {
    // Backend unreachable: the menu entry simply stays hidden for now.
  }
}

/** Called after an offer is accepted: the server answers `show` only for the very first one. */
export async function noteOfferAccepted() {
  try {
    const res = await fetch('/api/support/offer-accepted', { method: 'POST' })
    if (!res.ok) return
    const { show } = (await res.json()) as { show: boolean }
    store.set((s) => ({ ...s, unlocked: true }))
    if (show) window.setTimeout(() => store.set((s) => ({ ...s, open: s.open ?? 'accepted' })), AFTER_ACCEPT_MS)
  } catch {
    // Not worth bothering the user about: the offer itself was accepted.
  }
}
