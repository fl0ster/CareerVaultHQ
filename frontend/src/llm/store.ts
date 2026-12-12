import { QUEUE_JOB_FINISHED } from '../queue/api.ts'
import { createStore, useStore } from '../shell/store.ts'
import { type AllowanceUpdate, type LlmStatus, llmApi } from './api.ts'

/** Fallback for changes nothing announces (spend made by the scheduler, another device), in ms. */
const POLL_INTERVAL = 30_000

const store = createStore<LlmStatus | null>(null)

let timer: number | undefined
let controller: AbortController | null = null
let readers = 0

/** Asks the server whether the LLM is available; a failed request keeps the last status. */
export function refreshLlmStatus() {
  window.clearTimeout(timer)
  if (readers > 0) timer = window.setTimeout(refreshLlmStatus, POLL_INTERVAL)
  if (document.hidden) return
  controller?.abort()
  const current = new AbortController()
  controller = current
  llmApi
    .status(current.signal)
    .then((next) => store.set(next))
    .catch(() => {
      // Keep the last status; the next refresh tries again.
    })
}

const onVisible = () => {
  if (!document.hidden) refreshLlmStatus()
}

/** Polls only while something on screen reads the status: the first reader starts it, the last stops it. */
function subscribe(listener: () => void) {
  const unsubscribe = store.subscribe(listener)
  if (readers++ === 0) {
    refreshLlmStatus()
    window.addEventListener(QUEUE_JOB_FINISHED, refreshLlmStatus)
    window.addEventListener('focus', refreshLlmStatus)
    document.addEventListener('visibilitychange', onVisible)
  }
  return () => {
    unsubscribe()
    if (--readers === 0) {
      window.clearTimeout(timer)
      controller?.abort()
      window.removeEventListener(QUEUE_JOB_FINISHED, refreshLlmStatus)
      window.removeEventListener('focus', refreshLlmStatus)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }
}

const polled = { ...store, subscribe }

/** The full status (allowance, spend); null until loaded. */
export const useLlmStatus = () => useStore(polled)

export type LlmAccess = {
  /** LLM features can be used. True until the status is known, so nothing flickers on load. */
  available: boolean
  /** Why not, for a tooltip or hint; null while available. */
  message: string | null
}

/** One short line saying why AI features are off. */
export function shortReason(status: LlmStatus): string {
  if (status.reason === 'allowance_exhausted' && status.mode === 'tokens')
    return 'AI features are paused: your LLM tokens are used up until the administrator grants more (Settings → Cost)'
  return status.reason === 'allowance_exhausted'
    ? "AI features are paused: this month's LLM allowance is used up (Settings → Cost)"
    : 'AI features are off: no OpenRouter API key is configured'
}

/** Whether LLM-dependent features (AI buttons) should be enabled. */
export function useLlm(): LlmAccess {
  const status = useLlmStatus()
  if (!status || status.available) return { available: true, message: null }
  return { available: false, message: shortReason(status) }
}

/** Saves the allowance and shares the new status with everything showing it. */
export async function saveAllowance(update: AllowanceUpdate): Promise<LlmStatus> {
  const next = await llmApi.saveAllowance(update)
  store.set(next)
  return next
}
