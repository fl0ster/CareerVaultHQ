import { createStore, useStore } from '../shell/store.ts'

/** `GET /api/version`: this build and the latest release. */
export type UpdateInfo = {
  current: string
  latest: string | null
  update_available: boolean
  release_url: string | null
}

type Updates = {
  /** Null until loaded, and for good when there is nothing to offer (no check, or no answer). */
  info: UpdateInfo | null
  open: boolean
}

const store = createStore<Updates>({ info: null, open: false })

export const useUpdates = () => useStore(store)

export const openUpdate = () => store.set((s) => ({ ...s, open: true }))
export const closeUpdate = () => store.set((s) => ({ ...s, open: false }))

/** Asks the server whether a newer release exists; called once when the app starts. */
export async function loadUpdates() {
  try {
    const res = await fetch('/api/version')
    if (!res.ok) return
    const info = (await res.json()) as UpdateInfo
    if (info.update_available) store.set((s) => ({ ...s, info }))
  } catch {
    // Backend unreachable: simply no ribbon.
  }
}
