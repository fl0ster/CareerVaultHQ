import type { EntryKind, Transition, WorkHistoryEntry } from './api.ts'
import { isPoint, KIND_ORDER } from './kinds.ts'
import { linkedTransition, tenures } from './tenure.ts'

/*
 * Pure layout model shared by the timeline and the list.
 *
 * Time is measured in "month indices" (year * 12 + month0), possibly fractional for today.
 * An entry covers [start month, end month + 1), so "Jan 2020 – Mar 2020" spans 3 months.
 * Entries of all kinds share as few lanes as possible: overlapping entries go to separate
 * lanes, but any entry fills a free stretch of an existing lane. A certificate without an
 * end date is a single point (one month wide for the packing). A pending position
 * (starting in the future) is drawn one month wide from its start. Only positions count
 * towards the time employed and the gaps.
 *
 * Roles held one after another at one employer (a tenure: promotions and role changes, see
 * tenure.ts) are packed as one unit: they share a lane and a tone, and a role ends where the
 * next one starts, so the bars join up. Where they join, the end of one role and the start
 * of the next are a single "promotion" / "move" event.
 */

/**
 * The timeline has data tones of its own, distinct from the site's chrome colours but chosen to
 * sit beside them: positions alternate teal and orchid, education is sun yellow and certificates coral.
 */
export const TONES = ['teal', 'orchid'] as const
export const KIND_TONES = { education: 'sun', certificate: 'coral' } as const
export type Tone = (typeof TONES)[number] | (typeof KIND_TONES)[keyof typeof KIND_TONES]

export type Bar = {
  entry: WorkHistoryEntry
  kind: EntryKind
  start: number
  end: number
  ongoing: boolean
  /** A certificate without a duration: drawn as a marker at `start`. */
  point: boolean
  /** Starts in the future (an accepted offer). */
  pending: boolean
  lane: number
  tone: Tone
  /** Where the next entry in the same lane starts (`Infinity` when none); bounds a marker's label. */
  next: number
  /** Id of the first role of the tenure (the entry's own id when it stands alone). */
  tenure: number
  /** How the role continues the previous one at its employer; null when it doesn't. */
  transition: Transition | null
  /** The bar joins up with the previous / next role of its tenure. */
  joinedBefore: boolean
  joinedAfter: boolean
}

export type EventKind = 'start' | 'end' | 'point' | 'promotion' | 'move'

/** A tenure with more than one role: its whole span on the timeline. */
export type TenureSpan = { start: number; end: number; lane: number; tone: Tone; roles: number }

export type TimelineEvent = {
  at: number
  items: { kind: EventKind; bar: Bar }[]
}

export type TimelineModel = ReturnType<typeof layout>

export function monthIndex(iso: string): number {
  const [y, m] = iso.split('-').map(Number)
  return y * 12 + (m - 1)
}

export function todayIndex(): number {
  const now = new Date()
  const days = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate()
  return now.getFullYear() * 12 + now.getMonth() + (now.getDate() - 1) / days
}

export function monthLabel(index: number, style: 'short' | 'long' = 'long'): string {
  const i = Math.floor(index)
  const d = new Date(Math.floor(i / 12), i % 12, 1)
  return d.toLocaleDateString(undefined, style === 'long' ? { year: 'numeric', month: 'short' } : { month: 'short' })
}

/** "Mar 2021" of a `YYYY-MM-DD` date. */
export function formatMonth(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { year: 'numeric', month: 'short' })
}

export function formatDuration(months: number): string {
  const total = Math.max(1, Math.round(months))
  const y = Math.floor(total / 12)
  const m = total % 12
  const parts = []
  if (y) parts.push(`${y} yr${y === 1 ? '' : 's'}`)
  if (m) parts.push(`${m} mo${m === 1 ? '' : 's'}`)
  return parts.join(' ')
}

/** Where an entry sits on the timeline: start and (exclusive) end month. */
function span(entry: WorkHistoryEntry, today: number) {
  const start = monthIndex(entry.date_start)
  const point = isPoint(entry)
  const ongoing = entry.date_end === null && !point
  const end = point
    ? start + 1
    : ongoing
      ? entry.pending
        ? start + 1
        : Math.max(today, start + 0.5)
      : monthIndex(entry.date_end!) + 1
  return { start, end, ongoing, point }
}

/** A role ends where the next role of its tenure starts, so their bars join up. */
function joinTenure(unit: Bar[]) {
  unit.forEach((bar, i) => {
    const following = unit[i + 1]
    if (!following || following.start <= bar.start || bar.end < following.start) return
    bar.end = following.start
    bar.ongoing = false
    bar.joinedAfter = true
    following.joinedBefore = true
  })
}

export function layout(entries: WorkHistoryEntry[], today: number) {
  const sorted = [...entries].sort(
    (a, b) => a.date_start.localeCompare(b.date_start) || (a.date_end ?? '9').localeCompare(b.date_end ?? '9'),
  )
  const { rootOf } = tenures(entries)
  const bars: Bar[] = []
  const tenureSpans = new Map<number, TenureSpan>()
  const counts = { job: 0, education: 0, certificate: 0 } satisfies Record<EntryKind, number>
  // Packing units: the roles of a tenure together, any other entry on its own.
  const units = new Map<number, Bar[]>()
  for (const kind of KIND_ORDER) {
    for (const entry of sorted.filter((e) => e.kind === kind)) {
      const tenure = rootOf.get(entry.id) ?? entry.id
      const bar: Bar = {
        entry,
        kind,
        ...span(entry, today),
        pending: entry.pending,
        lane: 0,
        tone: kind === 'job' ? TONES[0] : KIND_TONES[kind],
        next: Infinity,
        tenure,
        transition: linkedTransition(entry),
        joinedBefore: false,
        joinedAfter: false,
      }
      units.set(tenure, [...(units.get(tenure) ?? []), bar])
      bars.push(bar)
      counts[kind] += 1
    }
  }
  // All kinds share the lanes, packed oldest first: an entry opens a new lane only when every
  // lane is taken at its start, so there are only as many lanes as entries ever overlap. Of the
  // free lanes it prefers one that already holds its kind (so kinds stay together), then the
  // topmost, with positions placed first on a tie so they keep to the top.
  const kindRank = (kind: EntryKind) => KIND_ORDER.indexOf(kind)
  const packing = [...units.values()]
    .map((unit) => {
      joinTenure(unit)
      return { unit, start: unit[0].start, end: Math.max(...unit.map((b) => b.end)) }
    })
    .sort((a, b) => a.start - b.start || kindRank(a.unit[0].kind) - kindRank(b.unit[0].kind))
  const laneEnds: number[] = []
  const laneKinds: EntryKind[] = []
  const laneBars: Bar[][] = []
  let jobUnits = 0
  for (const { unit, start, end } of packing) {
    const kind = unit[0].kind
    const free = laneEnds.flatMap((e, i) => (e <= start ? [i] : []))
    const lane = free.find((i) => laneKinds[i] === kind) ?? free[0] ?? laneEnds.length
    laneEnds[lane] = end
    laneKinds[lane] = kind
    const tone: Tone = kind === 'job' ? TONES[jobUnits++ % TONES.length] : KIND_TONES[kind]
    for (const bar of unit) {
      bar.lane = lane
      bar.tone = tone
      ;(laneBars[lane] ??= []).push(bar)
    }
    if (unit.length > 1) tenureSpans.set(unit[0].tenure, { start, end, lane, tone, roles: unit.length })
  }
  for (const row of laneBars) row.forEach((bar, i) => (bar.next = row[i + 1]?.start ?? Infinity))
  const lanes = laneEnds.length
  const byId = new Map(bars.map((b) => [b.entry.id, b]))

  const byAt = new Map<number, TimelineEvent>()
  const push = (at: number, kind: EventKind, bar: Bar) => {
    const ev = byAt.get(at) ?? { at, items: [] }
    ev.items.push({ kind, bar })
    byAt.set(at, ev)
  }
  for (const bar of bars) {
    if (bar.point) {
      push(bar.start, 'point', bar)
      continue
    }
    // Where two roles of a tenure join, the promotion / move into the next role is the only event.
    push(bar.start, bar.joinedBefore ? (bar.transition === 'promotion' ? 'promotion' : 'move') : 'start', bar)
    if (!bar.ongoing && !bar.joinedAfter) push(bar.end, 'end', bar)
  }
  const events = [...byAt.values()].sort((a, b) => a.at - b.at)
  const rank: Record<EventKind, number> = { end: 0, promotion: 1, move: 1, start: 1, point: 2 }
  for (const ev of events) ev.items.sort((a, b) => rank[a.kind] - rank[b.kind])

  // Gaps: holes in the union of all positions, plus months employed (for the summary).
  // Education and certificates neither close a gap nor count as employment.
  const gaps: { start: number; end: number }[] = []
  let covered = 0
  let cursor = -Infinity
  let runStart = 0
  for (const bar of bars.filter((b) => b.kind === 'job' && !b.pending).sort((a, b) => a.start - b.start)) {
    if (bar.start > cursor) {
      if (cursor !== -Infinity) {
        covered += cursor - runStart
        if (bar.start - cursor >= 1) gaps.push({ start: cursor, end: bar.start })
      }
      runStart = bar.start
    }
    cursor = Math.max(cursor, bar.end)
  }
  if (cursor !== -Infinity) covered += cursor - runStart

  const minStart = Math.min(...bars.map((b) => b.start))
  const maxEnd = Math.max(today, ...bars.map((b) => b.end))
  const rangeStart = Math.floor(minStart / 12) * 12
  const rangeEnd = Math.ceil((maxEnd + 0.01) / 12) * 12

  return { bars, byId, tenureSpans, events, gaps, covered, counts, rangeStart, rangeEnd, lanes: Math.max(1, lanes) }
}
