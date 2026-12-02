import { ChevronDown, EyeOff } from 'lucide-react'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useStuck } from '../shell/useStuck.ts'
import type { WorkHistoryEntry } from './api.ts'
import { countLabel, entryTitle, KIND_ORDER, KINDS } from './kinds.ts'
import { TRANSITIONS } from './tenure.ts'
import { type Bar, type EventKind, formatDuration, monthLabel, type TimelineModel } from './timeline-model.ts'

/*
 * Horizontal, scrollable timeline of the career: positions, education and certificates packed
 * into as few lanes as possible, each kind in its own style (education hatched, certificates as
 * thin bars or, without a duration, diamond markers). It sticks below the top bar while the page scrolls; a
 * pointer line marks the point in time the list underneath is scrolled to; with an entry's
 * details open, that entry is selected and centered instead. Above the lanes is
 * an event row (start / end markers, merged when they fall on the same boundary), behind
 * them are shaded career gaps and a "today" line, and below is the year/month axis.
 * Roles at one employer that follow each other (a promotion or a role change) are joined bars
 * of one colour, with a step marker where one role becomes the next; hovering or selecting one
 * outlines the whole time at the employer.
 */

/** Tooltip / screen reader wording of a timeline event: `[before, highlighted, after]`. */
function eventText(kind: EventKind, entry: WorkHistoryEntry): [string, string, string] {
  const at = entry.employer ? ` at ${entry.employer}` : ''
  if (kind === 'promotion') return [TRANSITIONS.promotion.to, entry.role, at]
  if (kind === 'move') return [TRANSITIONS.role_change.to, entry.role, at]
  if (entry.kind === 'job') {
    return kind === 'start' ? ['Joined ', entry.employer, ` as ${entry.role}`] : ['Left ', entry.employer, '']
  }
  if (kind === 'point') return ['Earned ', entry.role, entry.employer ? ` from ${entry.employer}` : '']
  if (entry.kind === 'education') {
    return kind === 'start' ? ['Started ', entry.role, at] : ['Finished ', entry.role, at]
  }
  return kind === 'start' ? ['Started ', entry.role, at] : ['Completed ', entry.role, at]
}

/** Month an event is shown under: an end boundary belongs to the month before it. */
const eventMonth = (kind: EventKind, at: number) => monthLabel(kind === 'end' ? at - 1 : at)

/** Marker of a certificate without a duration; the label shows when there is room for it. */
const MARKER = 18

const PAD = 32
const EVENT_ROW = 40
const LANE_H = 48
const LANE_GAP = 10
const AXIS_H = 34
const MIN_PPM = 4
const MAX_PPM = 96
const DEFAULT_PPM = 18
const FOLLOW_MARGIN = 40
/** Matches the phone breakpoint in work-history.css, where the timeline can fold. */
const PHONE = '(max-width: 600px)'

export default function WorkHistoryTimeline({
  model,
  today,
  activeId,
  pointer,
  focusId = null,
  onSelect,
}: {
  model: TimelineModel
  today: number
  activeId: number | null
  pointer: number | null
  /** Entry to center horizontally (the one whose details are open). */
  focusId?: number | null
  onSelect: (id: number) => void
}) {
  const { bars, byId, tenureSpans, events, gaps, covered, counts, rangeStart, rangeEnd, lanes } = model
  const [ppm, setPpm] = useState(DEFAULT_PPM)
  const [hoverId, setHoverId] = useState<number | null>(null)
  // On phones the timeline starts folded to its stats bar, so it doesn't take half the screen.
  const [collapsed, setCollapsed] = useState(() => window.matchMedia?.(PHONE).matches ?? false)
  // Crossing the breakpoint (rotating, resizing) resets it: wider screens have no toggle.
  useEffect(() => {
    const mq = window.matchMedia?.(PHONE)
    if (!mq) return
    const onChange = () => setCollapsed(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])
  const section = useRef<HTMLElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const barRefs = useRef(new Map<number, HTMLButtonElement>())
  // Month to keep under a given viewport x after a zoom; applied once the new width is laid out.
  const zoomAnchor = useRef<{ month: number; x: number } | null>(null)
  const drag = useRef<{ x: number; left: number; moved: boolean } | null>(null)
  const stuck = useStuck(section, true)

  const x = (month: number) => PAD + (month - rangeStart) * ppm
  const width = PAD * 2 + (rangeEnd - rangeStart) * ppm
  const lanesTop = EVENT_ROW
  const lanesHeight = lanes * LANE_H + (lanes - 1) * LANE_GAP
  const height = lanesTop + lanesHeight + 14 + AXIS_H

  const zoomTo = (factor: number, viewportX?: number) => {
    const el = scroller.current
    const clamped = Math.min(MAX_PPM, Math.max(MIN_PPM, ppm * factor))
    if (!el || clamped === ppm) return
    const vx = viewportX ?? el.clientWidth / 2
    zoomAnchor.current = { month: (el.scrollLeft + vx - PAD) / ppm + rangeStart, x: vx }
    setPpm(clamped)
  }

  useLayoutEffect(() => {
    const el = scroller.current
    const anchor = zoomAnchor.current
    if (!el || !anchor) return
    el.scrollLeft = PAD + (anchor.month - rangeStart) * ppm - anchor.x
    zoomAnchor.current = null
  }, [ppm, rangeStart])

  // Start (and, when unfolded, reopen) scrolled to the pointer, else the most recent end.
  useLayoutEffect(() => {
    const el = scroller.current
    if (!el || collapsed) return
    el.scrollLeft = pointer !== null ? x(pointer) - el.clientWidth / 2 : el.scrollWidth
    // Only on mount and when unfolded; the pointer is followed by the effect below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [collapsed])

  // Center the focused entry; the first time without animation (the page just opened on it).
  const centered = useRef(false)
  useLayoutEffect(() => {
    const el = scroller.current
    const bar = focusId != null ? byId.get(focusId) : undefined
    if (!el || !bar) return
    const mid = bar.point ? bar.start + 0.5 : (bar.start + bar.end) / 2
    el.scrollTo({ left: x(mid) - el.clientWidth / 2, behavior: centered.current ? 'smooth' : 'auto' })
    centered.current = true
    // Only when the focus moves; zooming keeps the user's view.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusId])

  // Keep the pointer horizontally in view as the page scrolls (but not while dragging).
  const followRef = useRef<() => void>(() => {})
  useLayoutEffect(() => {
    followRef.current = () => {
      const el = scroller.current
      if (!el || pointer === null || drag.current) return
      const px = x(pointer)
      if (px < el.scrollLeft + FOLLOW_MARGIN || px > el.scrollLeft + el.clientWidth - FOLLOW_MARGIN) {
        el.scrollLeft = px - el.clientWidth / 2
      }
    }
  })
  useLayoutEffect(() => {
    followRef.current()
  }, [pointer])

  // Publish our height so list items can scroll to just below the sticky timeline.
  useLayoutEffect(() => {
    const el = section.current
    const host = el?.parentElement
    if (!el || !host) return
    const update = () => host.style.setProperty('--wh-tl-h', `${el.offsetHeight}px`)
    update()
    const ro = new ResizeObserver(update)
    ro.observe(el)
    return () => {
      ro.disconnect()
      host.style.removeProperty('--wh-tl-h')
    }
  }, [])

  // Ctrl/Cmd + wheel (and trackpad pinch) zooms around the cursor. Needs a non-passive listener.
  const zoomRef = useRef(zoomTo)
  useLayoutEffect(() => {
    zoomRef.current = zoomTo
  })
  useEffect(() => {
    const el = scroller.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      zoomRef.current(Math.exp(-e.deltaY * 0.01), e.clientX - el.getBoundingClientRect().left)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const ordered = useMemo(() => [...bars].sort((a, b) => a.start - b.start), [bars])
  const onBarKey = (e: React.KeyboardEvent, bar: Bar) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    e.preventDefault()
    const next = ordered[ordered.indexOf(bar) + (e.key === 'ArrowRight' ? 1 : -1)]
    if (!next) return
    barRefs.current.get(next.entry.id)?.focus({ preventScroll: true })
    onSelect(next.entry.id)
  }

  // Mouse drag to pan; touch and trackpads already scroll natively.
  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== 'mouse' || e.button !== 0) return
    drag.current = { x: e.clientX, left: e.currentTarget.scrollLeft, moved: false }
  }
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x
    if (!d.moved && Math.abs(dx) < 4) return
    if (!d.moved) e.currentTarget.setPointerCapture(e.pointerId)
    d.moved = true
    e.currentTarget.scrollLeft = d.left - dx
  }
  const onPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    drag.current = null
    if (d?.moved) {
      e.currentTarget.releasePointerCapture(e.pointerId)
      // Swallow the click that follows a drag so it doesn't select a position.
      const swallow = (ev: MouseEvent) => ev.stopPropagation()
      window.addEventListener('click', swallow, { capture: true, once: true })
      setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 0)
    }
  }

  const years: number[] = []
  for (let m = rangeStart; m < rangeEnd; m += 12) years.push(m)
  const showMonths = ppm >= 30
  const showMonthTicks = ppm >= 9
  const span = rangeEnd - rangeStart

  const active = hoverId ?? activeId
  const activeBar = active !== null ? byId.get(active) : undefined
  const activeTenure = activeBar ? tenureSpans.get(activeBar.tenure) : undefined

  return (
    <section ref={section} className={`wh-tl${stuck ? ' stuck' : ''}${collapsed ? ' collapsed' : ''}`} aria-label="Career timeline">
      <header className="wh-tl-bar">
        <div className="wh-tl-stats">
          {counts.job > 0 && (
            <span>
              <strong>{formatDuration(covered)}</strong> employed
            </span>
          )}
          {KIND_ORDER.filter((kind) => counts[kind] > 0).map((kind) => {
            const Icon = KINDS[kind].icon
            const [count, ...rest] = countLabel(counts[kind], kind).split(' ')
            return (
              <span key={kind} className={`wh-tl-legend kind-${kind}`}>
                <i aria-hidden="true">
                  <Icon size={12} />
                </i>
                <strong>{count}</strong> <span className="wh-tl-legend-word">{rest.join(' ')}</span>
              </span>
            )
          })}
          {gaps.length > 0 && (
            <span>
              <strong>{gaps.length}</strong> gap{gaps.length === 1 ? '' : 's'}
            </span>
          )}
        </div>
        {collapsed && pointer !== null && <span className="wh-tl-now">{monthLabel(pointer)}</span>}
        <button
          type="button"
          className="icon-button wh-tl-toggle"
          aria-expanded={!collapsed}
          aria-controls="wh-tl-scroll"
          aria-label={collapsed ? 'Show timeline' : 'Hide timeline'}
          title={collapsed ? 'Show timeline' : 'Hide timeline'}
          onClick={() => setCollapsed((c) => !c)}
        >
          <ChevronDown size={18} aria-hidden="true" />
        </button>
      </header>

      <div
        ref={scroller}
        id="wh-tl-scroll"
        className="wh-tl-scroll"
        hidden={collapsed}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => (drag.current = null)}
      >
        <div className="wh-tl-canvas" style={{ width, height }}>
          {/* Year grid and axis */}
          {years.map((m) => (
            <div key={m} className="wh-tl-year" style={{ left: x(m), width: 12 * ppm, height }}>
              <span className="wh-tl-year-label" style={{ top: height - AXIS_H + 8 }}>
                {m / 12}
              </span>
            </div>
          ))}
          {showMonthTicks &&
            Array.from({ length: span }, (_, i) => rangeStart + i)
              .filter((m) => m % 12 !== 0)
              .map((m) => (
                <div key={m} className="wh-tl-month" style={{ left: x(m), top: height - AXIS_H }}>
                  {showMonths && <span>{monthLabel(m, 'short')}</span>}
                </div>
              ))}
          <div className="wh-tl-axis" style={{ top: height - AXIS_H, left: PAD, width: span * ppm }} />

          {/* Career gaps */}
          {gaps.map((g) => {
            const w = (g.end - g.start) * ppm
            return (
              <div
                key={g.start}
                className="wh-tl-gap"
                style={{ left: x(g.start), width: w, top: lanesTop - 6, height: lanesHeight + 12 }}
                title={`Gap: ${monthLabel(g.start)} – ${monthLabel(g.end - 1)} (${formatDuration(g.end - g.start)})`}
              >
                {w > 56 && <span>{formatDuration(g.end - g.start)} gap</span>}
              </div>
            )
          })}

          {/* Active/hovered position's span, projected onto the axis */}
          {activeBar && (
            <div
              className={`wh-tl-span tone-${activeBar.tone}`}
              style={{
                left: x(activeBar.start),
                width: (activeBar.end - activeBar.start) * ppm,
                top: lanesTop - 6,
                height: height - lanesTop + 6,
              }}
            />
          )}

          {/* The whole time at the employer of the active role, when it held several roles there */}
          {activeBar && activeTenure && (
            <div
              className={`wh-tl-tenure tone-${activeTenure.tone}`}
              style={{
                left: x(activeTenure.start) - 3,
                width: (activeTenure.end - activeTenure.start) * ppm + 6,
                top: lanesTop + activeTenure.lane * (LANE_H + LANE_GAP) - 3,
                height: LANE_H + 6,
              }}
              title={`${activeTenure.roles} roles at ${activeBar.entry.employer}, ${formatDuration(activeTenure.end - activeTenure.start)}`}
            />
          )}

          {/* Today */}
          <div className="wh-tl-today" style={{ left: x(today), top: 8, height: height - 8 - AXIS_H }}>
            <span>Today</span>
          </div>

          {/* Positions, education and certificates */}
          {bars.map((bar) => {
            const { entry } = bar
            const { icon: Icon, label: kindLabel } = KINDS[bar.kind]
            const isActive = entry.id === activeId
            const dim = active !== null && entry.id !== active
            const title = entryTitle(entry)
            const top = lanesTop + bar.lane * (LANE_H + LANE_GAP)
            const common = {
              ref: (el: HTMLButtonElement | null) => {
                if (el) barRefs.current.set(entry.id, el)
                else barRefs.current.delete(entry.id)
              },
              type: 'button' as const,
              'aria-current': isActive || undefined,
              onClick: () => onSelect(entry.id),
              onKeyDown: (e: React.KeyboardEvent) => onBarKey(e, bar),
              onMouseEnter: () => setHoverId(entry.id),
              onMouseLeave: () => setHoverId(null),
            }
            const offCv = entry.exclude_from_cv
            const state = `${isActive ? ' selected' : ''}${dim ? ' dim' : ''}${offCv ? ' off-cv' : ''}`
            const offCvLabel = offCv ? ', not on CV' : ''
            const offCvIcon = offCv && <EyeOff size={11} aria-label="Not on CV" className="wh-tl-off-cv" />

            if (bar.point) {
              // Room for the label up to the next entry in the lane, or the end of the canvas.
              const room = Math.min(bar.next - bar.start, rangeEnd - bar.start) * ppm - MARKER - 8
              return (
                <button
                  key={entry.id}
                  {...common}
                  className={`wh-tl-mark kind-${bar.kind} tone-${bar.tone}${state}`}
                  style={{ left: x(bar.start + 0.5) - MARKER / 2, top, height: LANE_H }}
                  aria-label={`${kindLabel}: ${title}, ${monthLabel(bar.start)}${offCvLabel}`}
                  title={`${title} (${monthLabel(bar.start)})${offCv ? ' · not on CV' : ''}`}
                >
                  <span className="wh-tl-mark-gem" aria-hidden="true">
                    <Icon size={11} />
                  </span>
                  {room > 40 && (
                    <span className="wh-tl-pos-label" style={{ maxWidth: room }}>
                      <strong>
                        {offCvIcon}
                        {entry.role}
                      </strong>
                      <small>
                        {[offCv && 'Not on CV', entry.employer, monthLabel(bar.start)].filter(Boolean).join(' · ')}
                      </small>
                    </span>
                  )}
                </button>
              )
            }

            const w = Math.max(6, (bar.end - bar.start) * ppm)
            // A course (certificate with a duration) is a slimmer bar than a position or a degree.
            const inset = bar.kind === 'certificate' ? 6 : 0
            const period = bar.pending
              ? `starts ${monthLabel(bar.start)}`
              : formatDuration(bar.end - bar.start)
            // A role joined to the previous one at its employer says how it got there instead.
            const org = bar.joinedBefore && bar.transition ? TRANSITIONS[bar.transition].past : entry.employer
            const joined = `${bar.joinedBefore ? ' joined-before' : ''}${bar.joinedAfter ? ' joined-after' : ''}`
            return (
              <button
                key={entry.id}
                {...common}
                className={`wh-tl-pos kind-${bar.kind} tone-${bar.tone}${bar.pending ? ' pending' : bar.ongoing ? ' ongoing' : ''}${joined}${state}`}
                style={{ left: x(bar.start), width: w, top: top + inset, height: LANE_H - 2 * inset }}
                aria-label={
                  bar.pending
                    ? `${kindLabel}: ${title}, pending, starts ${monthLabel(bar.start)}${offCvLabel}`
                    : `${kindLabel}: ${title}, ${monthLabel(bar.start)} to ${bar.ongoing ? 'present' : monthLabel(bar.end - 1)}, ${formatDuration(bar.end - bar.start)}${offCvLabel}`
                }
                title={`${title}${bar.pending ? ' (pending)' : ''}${offCv ? ' · not on CV' : ''}`}
              >
                <span className="wh-tl-pos-label">
                  <strong>
                    {offCvIcon}
                    {bar.kind !== 'job' && <Icon size={12} aria-hidden="true" />}
                    {entry.role}
                  </strong>
                  <small>{[offCv && 'Not on CV', org, period].filter(Boolean).join(' · ')}</small>
                </span>
              </button>
            )
          })}

          {/* Steps where one role at an employer becomes the next */}
          {bars
            .filter((bar) => bar.joinedBefore && bar.transition)
            .map((bar) => {
              const Icon = TRANSITIONS[bar.transition!].icon
              return (
                <span
                  key={`step-${bar.entry.id}`}
                  className={`wh-tl-step tone-${bar.tone}${bar.entry.id === active || bar.entry.previous_role_id === active ? ' active' : ''}`}
                  style={{ left: x(bar.start), top: lanesTop + bar.lane * (LANE_H + LANE_GAP) + LANE_H / 2 }}
                  aria-hidden="true"
                >
                  <Icon size={10} strokeWidth={2.5} />
                </span>
              )
            })}

          {/* Events */}
          {events.map((ev) => {
            const involved = ev.items.some((it) => it.bar.entry.id === active)
            const kinds = new Set(ev.items.map((it) => it.kind))
            const kind = kinds.size === 1 ? ev.items[0].kind : kinds.has('start') && kinds.has('end') ? 'switch' : 'mixed'
            const alignRight = x(ev.at) > width - 220
            const alignLeft = x(ev.at) < 120
            return (
              <button
                key={ev.at}
                type="button"
                className={`wh-tl-event ${kind}${involved ? ' active' : ''}`}
                style={{ left: x(ev.at), top: EVENT_ROW / 2 - 2 }}
                onClick={() => onSelect(ev.items[ev.items.length - 1].bar.entry.id)}
                aria-label={ev.items
                  .map((it) => `${eventText(it.kind, it.bar.entry).join('')} in ${eventMonth(it.kind, ev.at)}`)
                  .join('; ')}
              >
                <span className={`wh-tl-tip${alignRight ? ' right' : alignLeft ? ' left' : ''}`} aria-hidden>
                  {ev.items.map((it) => {
                    const [before, name, after] = eventText(it.kind, it.bar.entry)
                    const Icon = KINDS[it.bar.kind].icon
                    return (
                      <span key={`${it.kind}-${it.bar.entry.id}`} className="wh-tl-tip-row">
                        <i className={`tone-${it.bar.tone}`} />
                        {it.bar.kind !== 'job' && <Icon size={12} aria-hidden="true" />}
                        {before}
                        <strong>{name}</strong>
                        {after}
                        <em>{eventMonth(it.kind, ev.at)}</em>
                      </span>
                    )
                  })}
                </span>
              </button>
            )
          })}

          {/* Scroll position pointer */}
          {pointer !== null && (
            <div className="wh-tl-pointer" style={{ left: x(pointer), top: 4, height: height - 4 }} aria-hidden>
              <span>{monthLabel(pointer)}</span>
            </div>
          )}
        </div>
      </div>

    </section>
  )
}
