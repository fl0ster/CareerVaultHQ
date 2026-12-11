import { useEffect, useRef, useState } from 'react'
import type { QueueJob } from './api.ts'

/**
 * Pacing for the worker status. The queue fills in bursts (a feed sync queues dozens of
 * evaluations at once) and the worker can drain several between two polls; these hooks turn
 * that into a steady stream, so the user sees jobs coming in one after another.
 */

const COUNT_STEP_MS = 120

/** `target`, but counting up one at a time (a burst of 40 ticks up instead of jumping);
 * going down shows at once. */
export function useSteadyCount(target: number): number {
  const [shown, setShown] = useState(target)
  const [prevTarget, setPrevTarget] = useState(target)
  if (target !== prevTarget) {
    setPrevTarget(target)
    if (target < shown) setShown(target)
  }
  const behind = shown < target
  useEffect(() => {
    if (!behind) return
    const timer = window.setInterval(() => setShown((n) => Math.min(n + 1, target)), COUNT_STEP_MS)
    return () => window.clearInterval(timer)
  }, [behind, target])
  return shown
}

export const TICKER_SLOTS = 4
/** At most one chip enters or leaves per step. */
const STEP_MS = 750
/** How long a leaving chip stays to play its exit. */
export const EXIT_MS = 600

export type Chip = {
  job: QueueJob
  /** Its place in the lane: 0 sits next to the pill (the next job to run). */
  slot: number
  /** Set while it plays its exit: `pill` when it went on to run, `fade` otherwise. */
  leaving?: { at: number; to: 'pill' | 'fade' }
}

/** One step of the lane towards `pending` (in pickup order): drop finished exits, then let
 * one chip leave or, failing that, one enter. Returns `chips` itself when nothing changed. */
export function stepLane(chips: Chip[], pending: QueueJob[], now: number): Chip[] {
  const kept = chips.filter((c) => !c.leaving || now - c.leaving.at < EXIT_MS)
  const rank = new Map(pending.map((j, i) => [j.job_id, i]))
  const active = kept.filter((c) => !c.leaving)
  const order = (c: Chip) => rank.get(c.job.job_id) ?? -1

  // Gone from the queue: the one next to the pill went on to run, slides in.
  const gone = active.find((c) => !rank.has(c.job.job_id))
  // Pushed out of the lane by jobs queued in front of it.
  const extra = active.length > TICKER_SLOTS ? active.reduce((a, b) => (order(b) > order(a) ? b : a)) : undefined
  const leaving = gone ?? extra
  let next = kept
  if (leaving) {
    const to = gone && leaving.slot === 0 ? 'pill' : 'fade'
    next = kept.map((c) => (c === leaving ? { ...c, leaving: { at: now, to } } : c))
  } else if (active.length < Math.min(TICKER_SLOTS, pending.length)) {
    const shown = new Set(active.map((c) => c.job.job_id))
    const job = pending.find((j) => !shown.has(j.job_id))
    if (job) next = [...kept, { job, slot: TICKER_SLOTS }]
  }
  if (next === chips) return chips

  // Lay the staying chips out by pickup order, the next to run nearest the pill.
  const placed = next
    .filter((c) => !c.leaving)
    .sort((a, b) => order(a) - order(b))
    .map((c, slot) => ({ job: c.job, slot }))
  const bySlot = new Map(placed.map((c) => [c.job.job_id, c]))
  return next.map((c) => (c.leaving ? c : (bySlot.get(c.job.job_id) ?? c)))
}

/** The ticker's chips: the next jobs to run, entering from the far end one at a time. */
export function useTickerLane(pending: QueueJob[]): Chip[] {
  const [chips, setChips] = useState<Chip[]>([])
  const pendingRef = useRef(pending)
  useEffect(() => {
    pendingRef.current = pending
  }, [pending])

  const running = pending.length > 0 || chips.length > 0
  useEffect(() => {
    if (!running) return
    const tick = () => setChips((prev) => stepLane(prev, pendingRef.current, Date.now()))
    const timer = window.setInterval(tick, STEP_MS)
    return () => window.clearInterval(timer)
  }, [running])
  return chips
}
