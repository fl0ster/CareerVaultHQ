import { Undo2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { type EvaluatedJob, type EvaluatedJobDetail, type JobDecision } from './api.ts'
import RelevanceMeter from './RelevanceMeter.tsx'
import JobLink from './JobLink.tsx'
import SourcePostmark from './SourcePostmark.tsx'
import { formatSalary, WORK_MODES } from '../applications/api.ts'
import { CompanyTagBadge } from '../companies/CompanyTag.tsx'
import Magpie from '../mascot/Magpie.tsx'
import { CardOpenButton } from '../shell/OpenChevron.tsx'
import { openOnClick } from '../shell/openOnClick.ts'
import '../shell/decision.css'

/** Drag distance (px) past which letting go decides the card. */
const THRESHOLD = 120
/** Release speed (px/ms) that decides the card even when it was not dragged far. */
const FLICK_SPEED = 0.6
/** Pointer travel (px) below which a press counts as a click (opens the job), not a drag. */
const CLICK_SLOP = 6
/** Cards drawn under the top one, so the inbox reads as a deck. */
const DECK_DEPTH = 2
/** Fly-out duration in ms; matches `.swipe-card.leaving` in jobs.css. */
const FLY_MS = 220

type Props = {
  /** The inbox, oldest job first; the first job is the card on top. */
  jobs: EvaluatedJob[]
  busy: Set<number>
  errors: Map<number, string>
  canUndo: boolean
  undoing: boolean
  /** False while the deck is hidden (a job is open over the list): keyboard shortcuts are off. */
  active: boolean
  onDecide: (job: EvaluatedJob, decision: JobDecision) => Promise<boolean>
  onUndo: () => void
  onSelect: (job: EvaluatedJob) => void
  onRescored: (job: EvaluatedJobDetail) => void
  onOpenCompany: (companyId: string) => void
  /** The last card was decided and Pica's celebration has finished. */
  onCleared: () => void
}

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

/** Tinder-style inbox: one card at a time, swiped (or arrowed) right to apply, left to dismiss. */
export default function SwipeDeck({
  jobs,
  busy,
  errors,
  canUndo,
  undoing,
  active,
  onDecide,
  onUndo,
  onSelect,
  onRescored,
  onOpenCompany,
  onCleared,
}: Props) {
  const top = jobs[0] ?? null
  const under = jobs.slice(1, 1 + DECK_DEPTH)
  const [dx, setDx] = useState(0)
  const [dragging, setDragging] = useState(false)
  const [leaving, setLeaving] = useState<JobDecision | null>(null)
  const drag = useRef<{ x: number; t: number; lastX: number; lastT: number } | null>(null)
  /** Set when the last press moved the card, so its click does not open the job. */
  const dragged = useRef(false)
  const locked = top == null || busy.has(top.id) || leaving != null || undoing

  // A new top card (decided, undone, or the inbox refreshed) starts centred.
  const [shownId, setShownId] = useState(top?.id)
  if (shownId !== top?.id) {
    setShownId(top?.id)
    setDx(0)
    setLeaving(null)
  }

  const decide = async (decision: JobDecision) => {
    if (!top || locked) return
    if (reducedMotion()) {
      await onDecide(top, decision)
      return
    }
    setLeaving(decision)
    const [ok] = await Promise.all([onDecide(top, decision), new Promise((r) => window.setTimeout(r, FLY_MS))])
    // On failure the card comes back with its error; on success the next card takes its place.
    if (!ok) {
      setLeaving(null)
      setDx(0)
    }
  }

  // Keep the latest handlers for the window listener without re-binding it every render.
  const keys = useRef({ decide, onUndo, canUndo, undoing, active })
  useEffect(() => {
    keys.current = { decide, onUndo, canUndo, undoing, active }
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // The deck stays mounted (hidden) under an open job: its keys must not act on it unseen.
      if (!keys.current.active) return
      const target = e.target as HTMLElement | null
      if (target?.closest('input, textarea, select, [contenteditable="true"], dialog')) return
      if (e.altKey || e.ctrlKey) return
      const { decide, onUndo, canUndo, undoing } = keys.current
      if (e.key === 'ArrowRight' && !e.metaKey) decide('accepted')
      else if (e.key === 'ArrowLeft' && !e.metaKey) decide('rejected')
      else if ((e.key === 'Backspace' && !e.metaKey) || (e.key === 'z' && e.metaKey)) {
        if (!canUndo || undoing) return
        onUndo()
      } else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (locked || e.button !== 0) return
    if ((e.target as HTMLElement).closest('button, a, [data-no-drag]')) return
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { x: e.clientX, t: e.timeStamp, lastX: e.clientX, lastT: e.timeStamp }
    dragged.current = false
    setDragging(true)
  }
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    if (!d) return
    d.lastX = e.clientX
    d.lastT = e.timeStamp
    if (Math.abs(e.clientX - d.x) > CLICK_SLOP) dragged.current = true
    setDx(e.clientX - d.x)
  }
  const onPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    drag.current = null
    setDragging(false)
    if (!d) return
    const total = e.clientX - d.x
    const speed = (e.clientX - d.lastX) / Math.max(1, e.timeStamp - d.lastT)
    const fast = Math.abs(speed) > FLICK_SPEED && Math.abs(total) > 30
    if (Math.abs(total) > THRESHOLD || fast) decide(total > 0 ? 'accepted' : 'rejected')
    else setDx(0)
  }

  if (!top) {
    // The last card is gone: Pica celebrates, then the page hides the section.
    return (
      <div className="swipe-deck">
        <div className="swipe-cleared" role="status">
          <Magpie size={96} celebrate onCelebrateEnd={onCleared} />
          <p>All caught up. Nothing left to decide.</p>
        </div>
      </div>
    )
  }

  const offset = leaving === 'accepted' ? window.innerWidth : leaving === 'rejected' ? -window.innerWidth : dx
  const lean = Math.max(-1, Math.min(1, offset / THRESHOLD))
  const hint = lean > 0.25 ? 'accept' : lean < -0.25 ? 'reject' : null
  const error = errors.get(top.id)
  const mode = WORK_MODES.find((m) => m.key === top.work_mode)?.label
  const salary = formatSalary(top.salary)

  return (
    <div className="swipe-deck">
      <div className="swipe-stack" style={{ ['--depth' as string]: under.length }}>
        {under
          .map((job, i) => (
            <div key={job.id} className="swipe-card under" style={{ ['--i' as string]: i + 1 }} aria-hidden="true" />
          ))
          .reverse()}
        <div
          key={top.id}
          className={['swipe-card', 'top', 'decision-card', 'clickable-card', dragging ? 'dragging' : '', leaving ? 'leaving' : '', hint ?? '']
            .filter(Boolean)
            .join(' ')}
          style={{
            transform: `translateX(${offset}px) rotate(${lean * 6}deg)`,
            ['--lean' as string]: Math.abs(lean),
          }}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onClick={(e) => {
            if (dragged.current) {
              dragged.current = false
              return
            }
            openOnClick(() => onSelect(top))(e)
          }}
          aria-busy={busy.has(top.id)}
        >
          <span className="swipe-stamp accept" aria-hidden="true">
            Apply
          </span>
          <span className="swipe-stamp reject" aria-hidden="true">
            Pass
          </span>
          <SourcePostmark source={top.source} />
          <div className="swipe-open" data-no-drag>
            <CardOpenButton label={`Open ${top.title ?? 'this job'}`} onOpen={() => onSelect(top)} />
          </div>
          <div className="swipe-body">
            <div className="swipe-meter" data-no-drag data-no-open>
              <RelevanceMeter
                relevance={top.evaluation.relevance}
                outdated={top.evaluation.outdated}
                explanation={top.evaluation.explanation}
                growthReach={top.evaluation.growth_reach}
                workModeExcluded={top.evaluation.work_mode_excluded}
                locationExcluded={top.evaluation.location_excluded}
                workMode={top.work_mode}
                jobId={top.id}
                companyId={top.company_id}
                filteredOut={top.company_filtered_out}
                onRescored={onRescored}
              />
            </div>
            <h3 className="job-title item-title swipe-title">
              {top.title ?? top.link}
              <JobLink href={top.link} title={top.title} />
            </h3>
            {(mode || salary) && (
              <div className="job-meta swipe-meta swipe-terms">
                {mode && <span>{mode}</span>}
                {salary && <span>{salary}</span>}
              </div>
            )}
            <div className="job-meta swipe-meta">
              {top.company && (
                <span className="job-company" data-no-drag>
                  {top.company_id != null ? (
                    <CompanyTagBadge
                      companyId={top.company_id}
                      tag={top.company_tag}
                      filteredOut={top.company_filtered_out}
                      name={top.company}
                      onOpenCompany={onOpenCompany}
                    />
                  ) : (
                    top.company
                  )}
                </span>
              )}
            </div>
            {error && <p className="error">{error}</p>}
          </div>
          <footer className="decision-bar" data-no-open>
            <button
              type="button"
              onClick={() => decide('rejected')}
              disabled={locked}
              title="Not interested (←)"
              aria-label={`Decline ${top.title ?? 'this job'}`}
            >
              <span aria-hidden="true">✕</span> Decline
            </button>
            <button
              type="button"
              onClick={() => decide('accepted')}
              disabled={locked}
              title="Create an application (→)"
              aria-label={`Accept ${top.title ?? 'this job'} and create an application`}
            >
              <span aria-hidden="true">✓</span> Accept
            </button>
          </footer>
        </div>
      </div>
      <button
        type="button"
        className="secondary swipe-undo"
        onClick={onUndo}
        disabled={!canUndo || undoing || leaving != null}
        title="Back: undo the last decision (Backspace)"
        aria-label="Undo the last decision"
      >
        <Undo2 size={18} aria-hidden="true" />
      </button>
    </div>
  )
}
