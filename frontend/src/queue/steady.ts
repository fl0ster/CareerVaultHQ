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
/** Arrivals are paced: at most one chip enters per step. */
const STEP_MS = 1800
/** How long a leaving chip stays to play its exit. */
export const EXIT_MS = 1200

export type Chip = {
  job: QueueJob
  /** Its place in the lane: 0 sits next to the pill (the next job to run). */
  slot: number
  /** Set while it plays its exit: `pill` when it went on to run, `fade` otherwise. `at` is
   * when the lane noticed (0 until the next step), for clearing it once the exit has played. */
  leaving?: { at: number; to: 'pill' | 'fade' }
}

/**
 * The lane as `pending` (in pickup order) has it right now. Departures are never paced: a
 * chip whose job left the queue slides into the pill at once, so the ticker agrees with the
 * jobs list, and the staying chips close up. Chips pushed past the last slot by jobs queued
 * in front of them fade. Only arrivals wait for `stepLane`.
 */
export function layoutLane(chips: Chip[], pending: QueueJob[]): Chip[] {
  const rank = new Map(pending.map((j, i) => [j.job_id, i]))
  const staying = chips
    .filter((c) => !c.leaving && rank.has(c.job.job_id))
    .sort((a, b) => rank.get(a.job.job_id)! - rank.get(b.job.job_id)!)
  const slots = new Map(staying.map((c, slot) => [c.job.job_id, slot]))
  return chips.map((c) => {
    if (c.leaving) return c
    const slot = slots.get(c.job.job_id)
    if (slot === undefined) return { ...c, leaving: { at: 0, to: 'pill' } }
    if (slot >= TICKER_SLOTS) return { ...c, leaving: { at: 0, to: 'fade' } }
    return slot === c.slot ? c : { ...c, slot }
  })
}

/** One paced step: settle the lane (stamping new exits with `now`, dropping exits that have
 * played), then let one more job enter if a slot is free. Returns `chips` itself when
 * nothing changed. */
export function stepLane(chips: Chip[], pending: QueueJob[], now: number): Chip[] {
  const settled = layoutLane(chips, pending)
    .map((c) => (c.leaving && c.leaving.at === 0 ? { ...c, leaving: { ...c.leaving, at: now } } : c))
    .filter((c) => !c.leaving || now - c.leaving.at < EXIT_MS)
  const shown = new Set(settled.filter((c) => !c.leaving).map((c) => c.job.job_id))
  const job = shown.size < TICKER_SLOTS ? pending.find((j) => !shown.has(j.job_id)) : undefined
  const next = job ? layoutLane([...settled, { job, slot: TICKER_SLOTS }], pending) : settled
  const same = next.length === chips.length && next.every((c, i) => sameChip(c, chips[i]))
  return same ? chips : next
}

function sameChip(a: Chip, b: Chip): boolean {
  return a.job === b.job && a.slot === b.slot && a.leaving?.at === b.leaving?.at && a.leaving?.to === b.leaving?.to
}

/** The ticker's chips: the next jobs to run. They enter from the far end one at a time and
 * leave as soon as the worker takes them (`layoutLane`). */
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
  return layoutLane(chips, pending)
}
