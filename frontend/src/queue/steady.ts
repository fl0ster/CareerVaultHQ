import { useEffect, useRef, useState } from 'react'
import type { QueueJob } from './api.ts'

/**
 * The incoming-jobs ticker's lane. The pacing itself happens in the worker (a feed sync's
 * evaluations start one every few seconds), so the lane mirrors the queue: a chip leaves the
 * moment its job starts, and new chips come in quickly one after another, so a freshly filled
 * queue still lines up chip by chip instead of popping in all at once.
 */

/** At most one chip enters per step. */
const STEP_MS = 450
/** How long a leaving chip stays to play its exit. */
export const EXIT_MS = 2400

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
 * jobs list, and the staying chips close up. Chips pushed past the last of the lane's `slots`
 * (by jobs queued in front of them, or a narrower window) fade. Only arrivals wait for `stepLane`.
 */
export function layoutLane(chips: Chip[], pending: QueueJob[], slots: number): Chip[] {
  const rank = new Map(pending.map((j, i) => [j.job_id, i]))
  const staying = chips
    .filter((c) => !c.leaving && rank.has(c.job.job_id))
    .sort((a, b) => rank.get(a.job.job_id)! - rank.get(b.job.job_id)!)
  const slotOf = new Map(staying.map((c, slot) => [c.job.job_id, slot]))
  return chips.map((c) => {
    if (c.leaving) return c
    const slot = slotOf.get(c.job.job_id)
    if (slot === undefined) return { ...c, leaving: { at: 0, to: 'pill' } }
    if (slot >= slots) return { ...c, leaving: { at: 0, to: 'fade' } }
    return slot === c.slot ? c : { ...c, slot }
  })
}

/** One paced step: settle the lane (stamping new exits with `now`, dropping exits that have
 * played), then let one more job enter if a slot is free. A chip that enters while another
 * slides into the pill moves up with the rest of the lane. Returns `chips` itself when nothing changed. */
export function stepLane(chips: Chip[], pending: QueueJob[], slots: number, now: number): Chip[] {
  const settled = layoutLane(chips, pending, slots)
    .map((c) => (c.leaving && c.leaving.at === 0 ? { ...c, leaving: { ...c.leaving, at: now } } : c))
    .filter((c) => !c.leaving || now - c.leaving.at < EXIT_MS)
  const shown = new Set(settled.filter((c) => !c.leaving).map((c) => c.job.job_id))
  const job = shown.size < slots ? pending.find((j) => !shown.has(j.job_id)) : undefined
  const next = job ? layoutLane([...settled, { job, slot: slots }], pending, slots) : settled
  const same = next.length === chips.length && next.every((c, i) => sameChip(c, chips[i]))
  return same ? chips : next
}

function sameChip(a: Chip, b: Chip): boolean {
  return a.job === b.job && a.slot === b.slot && a.leaving?.at === b.leaving?.at && a.leaving?.to === b.leaving?.to
}

/** The ticker's chips: the next jobs to run, as many as the lane has `slots` for. They enter from the far end one at a time and
 * leave as soon as the worker takes them (`layoutLane`). */
export function useTickerLane(pending: QueueJob[], slots: number): Chip[] {
  const [chips, setChips] = useState<Chip[]>([])
  // When the queue changes, step in the same render, so a chip freed up by a departure enters
  // in the very frame the lane starts moving up. (`now` 0 leaves stamping exits to the timer.)
  const [seen, setSeen] = useState(pending)
  if (seen !== pending) {
    setSeen(pending)
    setChips((prev) => stepLane(prev, pending, slots, 0))
  }
  const pendingRef = useRef(pending)
  useEffect(() => {
    pendingRef.current = pending
  }, [pending])

  const running = pending.length > 0 || chips.length > 0
  useEffect(() => {
    if (!running) return
    const tick = () => setChips((prev) => stepLane(prev, pendingRef.current, slots, Date.now()))
    const timer = window.setInterval(tick, STEP_MS)
    return () => window.clearInterval(timer)
  }, [running, slots])
  return layoutLane(chips, pending, slots)
}
