import { type CSSProperties, type SyntheticEvent, useEffect, useId, useRef, useState } from 'react'
import { type LucideIcon, MapPin } from 'lucide-react'
import { createPortal } from 'react-dom'
import { type EvaluatedJobDetail, jobsApi } from './api.ts'
import { describeError } from '../cv/api.ts'
import { useCompanyFilteredOut } from '../companies/tags.ts'
import { GROWTH_REACH_LABELS } from '../candidate-profile/api.ts'
import { WORK_MODES, type WorkMode } from '../applications/api.ts'
import { useLlm } from '../llm/store.ts'
import MagpieSays from '../mascot/MagpieSays.tsx'
import { MODE_ICONS } from './workModeIcons.ts'

/** How often a re-scored job is checked, in ms. */
const RESCORE_POLL_MS = 2_500
/** Give up waiting for a re-score after this long, in ms. */
const RESCORE_TIMEOUT_MS = 3 * 60_000
/** Width of the hover popup in px (keep in sync with `.relevance-tip` in jobs.css). */
const TIP_WIDTH = 240
/** Width of the popup holding a score explanation in px (`.relevance-tip.wide`). */
const TIP_WIDTH_WIDE = 360
/** Room the popup needs below the meter before it opens above it instead, in px. */
const TIP_ROOM_BELOW = 160
/** The same for the popup holding a score explanation, which runs to some nine lines. */
const TIP_ROOM_BELOW_WIDE = 260
/** Gap between the meter and the popup, and the popup and the viewport edge, in px. */
const TIP_GAP = 8

/** Fixed-position style placing the popup under (or, near the bottom, above) `anchor`,
 * horizontally kept inside the viewport. */
function tipPosition(anchor: DOMRect, width: number, roomBelow: number): CSSProperties {
  const left = Math.max(TIP_GAP, Math.min(anchor.left - TIP_GAP, window.innerWidth - width - TIP_GAP))
  return anchor.bottom + roomBelow > window.innerHeight
    ? { left, bottom: window.innerHeight - anchor.top + TIP_GAP }
    : { left, top: anchor.bottom + TIP_GAP }
}

/** Segments on each side of the threshold. */
const SEGMENTS = 3
/** Gauge geometry in viewBox units (keep the viewBox in sync): hub centre, ring radii and
 * the needle length. */
const CX = 22
const CY = 21
const R_OUT = 19
const R_IN = 11.5
const R_NEEDLE = 15
/** Width of the straight gap between neighbouring segments (and at the threshold), in
 * viewBox units: the same at the inner and outer edge, so segments read as divided by lines. */
const GAP = 1.6

const point = (r: number, deg: number) => {
  const a = (deg * Math.PI) / 180
  return `${(CX + r * Math.cos(a)).toFixed(2)} ${(CY - r * Math.sin(a)).toFixed(2)}`
}

/** Angle (degrees) that half a gap takes up at radius `r`. */
const halfGap = (r: number) => (Math.asin(GAP / 2 / r) * 180) / Math.PI

/** Annular sector between the dividers at angles `from` and `to` (degrees, 0 = right,
 * 180 = left, from > to), each edge set back by half a gap of constant width. */
const sector = (from: number, to: number) => {
  const o = halfGap(R_OUT)
  const i = halfGap(R_IN)
  return (
    `M${point(R_OUT, from - o)}A${R_OUT} ${R_OUT} 0 0 1 ${point(R_OUT, to + o)}` +
    `L${point(R_IN, to + i)}A${R_IN} ${R_IN} 0 0 0 ${point(R_IN, from - i)}Z`
  )
}

/** The segments per side (below, above), each ordered outward from the threshold. */
const SEGMENT_PATHS = [-1, 1].map((side) =>
  Array.from({ length: SEGMENTS }, (_, i) => {
    const span = 90 / SEGMENTS
    const near = i * span
    const far = (i + 1) * span
    return side > 0 ? sector(90 - near, 90 - far) : sector(90 + far, 90 + near)
  }),
)

/** The needle and its round hub as one shape: a taper to the tip over a half circle. */
const HUB = 2.2
const NEEDLE_PATH =
  `M${CX - HUB} ${CY}L${CX} ${CY - R_NEEDLE}L${CX + HUB} ${CY}` + `A${HUB} ${HUB} 0 0 1 ${CX - HUB} ${CY}Z`

/** Box of the icon that replaces the needle of an excluded job (viewBox units): centred on
 * the needle's axis, inside the inner ring, resting on the hub line. */
const EXCLUDED_ICON = { size: 11, x: CX - 5.5, y: CY - 11 }

/** How the job-matching settings shaped a score, for the label and the popup. */
function matchingBasis(
  growthReach: number | null | undefined,
  workModeExcluded: boolean,
  locationExcluded: boolean,
): string | null {
  if (locationExcluded) return 'Filtered out: the job does not accept candidates from the country in your personal details'
  if (workModeExcluded) return 'Filtered out by the work modes in your personal details'
  if (growthReach === null || growthReach === undefined) return null
  return `Scored for career growth: ${GROWTH_REACH_LABELS[growthReach] ?? growthReach}`
}

type Props = {
  relevance: number
  /** Scored against an earlier work history: drawn faded and hatched, and clickable to
   * re-score when `onRescored` is given. */
  outdated?: boolean
  /** The job the score belongs to (`jobs.id`). Makes the meter clickable: a current score
   * explains itself, an outdated one re-scores (with `onRescored`). */
  jobId?: number
  /** Called with the job once it is scored against the latest profile. */
  onRescored?: (job: EvaluatedJobDetail) => void
  /** The score's stored explanation, if one was generated already: shown on hover
   * straight away, without asking the server. */
  explanation?: string | null
  /** The job's company (`companies.id`), to follow "filter out" changes made in this session. */
  companyId?: string | null
  /** The company is filtered out of To decide (as loaded): the lit segments take the
   * below-threshold colour even for a positive score. */
  filteredOut?: boolean
  /** Career-growth level (0-4) the score was made with; `null` for scores made before the
   * setting existed. Named in the popup. */
  growthReach?: number | null
  /** The job's work mode is unchecked in the personal details: it is still scored, but the
   * needle gives way to the icon of `workMode` over dimmed segments (the exact score is in
   * the label and the popup). */
  workModeExcluded?: boolean
  /** The job's work mode, shown in place of the gauge when it is excluded. */
  workMode?: WorkMode | null
  /** The posting does not accept candidates from the country in the personal details: it is
   * still scored, but the needle gives way to a location pin over dimmed segments (the exact
   * score is in the label and the popup). Takes precedence over `workModeExcluded`. */
  locationExcluded?: boolean
}

/** Enqueue a re-score of `jobId` and poll the job until its score is current. */
async function rescoreJob(jobId: number, signal: AbortSignal): Promise<EvaluatedJobDetail> {
  await jobsApi.rescore(jobId)
  const deadline = Date.now() + RESCORE_TIMEOUT_MS
  for (;;) {
    const job = await jobsApi.get(jobId, signal)
    if (job.evaluation && !job.evaluation.outdated) return job
    if (Date.now() > deadline) throw new Error('re-scoring is taking too long, try again later')
    await new Promise((resolve) => window.setTimeout(resolve, RESCORE_POLL_MS))
    signal.throwIfAborted()
  }
}

/** Where the popup is shown and whether a click pinned it open (it then stays open when
 * the pointer leaves, until a click elsewhere, Escape, a scroll or a resize). */
type Tip = { style: CSSProperties; pinned: boolean }

/** The explanation fetched for the score `relevance`; a different score (re-scored job)
 * needs a new one. */
type Explanation = { relevance: number; text: string }

/**
 * The gauge drawing alone: segments lit on the score's side up to `value` (-1 to 1) and the
 * needle, or `excludedIcon` in the needle's place. No data or behaviour of its own, so it can
 * also draw a still picture of a score (a marketing page, say). Goes inside a `.relevance` span.
 */
export function RelevanceGauge({ value, excludedIcon: ExcludedIcon = null }: { value: number; excludedIcon?: LucideIcon | null }) {
  /** Segments lit on the score's side: at least one, even at the threshold (above side). */
  const lit = Math.max(1, Math.ceil(Math.abs(value) * SEGMENTS - 1e-9))
  const litSide = value >= 0 ? 1 : 0
  return (
    <svg className="relevance-gauge" viewBox="0 0 44 23" aria-hidden="true">
      {SEGMENT_PATHS.map((side, sideIndex) =>
        side.map((d, i) => {
          const on = sideIndex === litSide && i < lit
          return (
            <path
              key={`${sideIndex}-${i}`}
              d={d}
              className={on ? 'relevance-seg on' : 'relevance-seg'}
              style={on ? ({ '--seg': i } as CSSProperties) : undefined}
            />
          )
        }),
      )}
      {ExcludedIcon ? (
        <ExcludedIcon
          className="relevance-excluded-icon"
          x={EXCLUDED_ICON.x}
          y={EXCLUDED_ICON.y}
          width={EXCLUDED_ICON.size}
          height={EXCLUDED_ICON.size}
        />
      ) : (
        <path
          className="relevance-needle"
          d={NEEDLE_PATH}
          style={{ transform: `rotate(${(value * 90).toFixed(1)}deg)` }}
        />
      )}
    </svg>
  )
}

/** Small segmented half-gauge for a relevance in [-1, 1]: the threshold is the top of the
 * arc, segments light up from it rightwards above the threshold and leftwards below, and a
 * needle points at the exact value. Every score lights at least one segment (a score
 * exactly at the threshold lights the first one above it), so it still reads at a glance. No numbers; those are in the tooltip.
 * An outdated score is drawn faded over a hatched track; clicking it re-scores the job.
 * Clicking a current score shows a short LLM-written explanation of it. */
export default function RelevanceMeter({
  relevance,
  outdated = false,
  jobId,
  onRescored,
  explanation: storedExplanation = null,
  companyId,
  filteredOut,
  growthReach = null,
  workModeExcluded = false,
  workMode = null,
  locationExcluded = false,
}: Props) {
  const llm = useLlm()
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [explanation, setExplanation] = useState<Explanation | null>(null)
  /** The hover / pinned popup; `null` while it is closed. */
  const [tip, setTip] = useState<Tip | null>(null)
  const tipId = useId()
  const wrapperRef = useRef<HTMLSpanElement>(null)
  const tipRef = useRef<HTMLSpanElement>(null)
  const controllerRef = useRef<AbortController | null>(null)
  useEffect(() => () => controllerRef.current?.abort(), [])

  // The popup is fixed to the viewport: close it as soon as anything scrolls or resizes.
  // A pinned popup also closes on Escape and on a click outside the meter.
  const tipOpen = tip !== null
  const tipPinned = tip?.pinned ?? false
  useEffect(() => {
    if (!tipOpen) return
    const close = () => setTip(null)
    const onPointerDown = (e: PointerEvent) => {
      // The popup is portalled out of the wrapper, so it is checked on its own.
      const target = e.target as Node
      if (!wrapperRef.current?.contains(target) && !tipRef.current?.contains(target)) close()
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
    }
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    if (tipPinned) {
      document.addEventListener('pointerdown', onPointerDown, true)
      document.addEventListener('keydown', onKeyDown)
    }
    return () => {
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
      document.removeEventListener('pointerdown', onPointerDown, true)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [tipOpen, tipPinned])

  const value = Math.max(-1, Math.min(1, relevance))
  const above = value > 0
  const isFilteredOut = useCompanyFilteredOut(companyId, filteredOut)
  const threshold = above ? 'Above the relevance threshold' : value < 0 ? 'Below the relevance threshold' : 'At the relevance threshold'
  /** Kept out of the inbox by the job-matching settings, whatever the score. */
  const excluded = locationExcluded || workModeExcluded
  const basis = matchingBasis(growthReach, workModeExcluded, locationExcluded)
  const modeLabel = WORK_MODES.find((m) => m.key === workMode)?.label
  /** Shown in place of the needle for an excluded job. */
  const ExcludedIcon = locationExcluded ? MapPin : workModeExcluded && workMode ? MODE_ICONS[workMode] : null
  const label = [
    locationExcluded
      ? 'Location filtered out'
      : workModeExcluded
        ? `Work mode filtered out${modeLabel ? ` (${modeLabel})` : ''}`
        : null,
    excluded ? threshold.toLowerCase() : threshold,
    isFilteredOut ? 'company filtered out' : null,
  ]
    .filter(Boolean)
    .join(', ')
  const score = `${label} (${value > 0 ? '+' : ''}${value.toFixed(2)})`
  /** The plain `title` / `aria-label`: the score plus the settings it was made with. */
  const withBasis = (text: string) => (basis && !excluded ? `${text}. ${basis}` : text)

  // Without the LLM an outdated score cannot be redone (a plain meter), and a score can only
  // show the explanation it already has.
  const rescoreMode = outdated && jobId !== undefined && onRescored !== undefined && llm.available
  const explainMode = !outdated && jobId !== undefined
  const explained = !explainMode
    ? null
    : explanation?.relevance === relevance
      ? explanation.text
      : storedExplanation

  const classes = ['relevance']
  // A filtered-out company's job is lit in the below-threshold colour whatever its score
  // (the needle still shows the real value).
  if (value >= 0 && !isFilteredOut) classes.push('above')
  if (outdated) classes.push('outdated')
  if (running && rescoreMode) classes.push('rescoring')
  if (excluded) classes.push('excluded')

  const meter = (
    <span
      className={classes.join(' ')}
      role="meter"
      aria-valuemin={-1}
      aria-valuemax={1}
      aria-valuenow={value}
      aria-label={withBasis(outdated ? `${label}, scored against an earlier work history` : label)}
      title={
        rescoreMode || explainMode
          ? undefined
          : withBasis(outdated ? `${score}, scored against an earlier work history` : score)
      }
    >
      <RelevanceGauge value={value} excludedIcon={ExcludedIcon} />
    </span>
  )
  if (jobId === undefined || !(rescoreMode || explainMode)) return meter

  const rescore = async () => {
    if (running || !onRescored) return
    const controller = new AbortController()
    controllerRef.current = controller
    setRunning(true)
    setError(null)
    try {
      onRescored(await rescoreJob(jobId, controller.signal))
    } catch (e) {
      if (!controller.signal.aborted) setError(describeError(e))
    } finally {
      if (!controller.signal.aborted) setRunning(false)
    }
  }

  const explain = async () => {
    if (running || explained || !llm.available) return
    const controller = new AbortController()
    controllerRef.current = controller
    setRunning(true)
    setError(null)
    try {
      const { explanation: text } = await jobsApi.explain(jobId, controller.signal)
      setExplanation({ relevance, text })
    } catch (e) {
      if (!controller.signal.aborted) setError(describeError(e))
    } finally {
      if (!controller.signal.aborted) setRunning(false)
    }
  }

  const position = (el: HTMLElement) =>
    explainMode
      ? tipPosition(el.getBoundingClientRect(), TIP_WIDTH_WIDE, TIP_ROOM_BELOW_WIDE)
      : tipPosition(el.getBoundingClientRect(), TIP_WIDTH, TIP_ROOM_BELOW)

  /** The explanation failed: "Click to try again" is shown, on the meter and the popup. */
  const retryable = explainMode && !running && error !== null && !explained

  // A span rather than a <button>: the meter can sit inside a clickable row (itself a
  // button, e.g. on the Applications tab), so the click must not reach the row.
  const activate = (e: SyntheticEvent<HTMLElement>) => {
    e.stopPropagation()
    e.preventDefault()
    if (rescoreMode) {
      rescore()
      return
    }
    // On a pinned popup a click retries a failed explanation, and otherwise closes it.
    if (tip?.pinned) {
      if (retryable) explain()
      else setTip(null)
      return
    }
    setTip({ style: position(e.currentTarget), pinned: true })
    explain()
  }
  // The popup is portalled to <body>: list rows create stacking contexts (opacity,
  // transforms) that would otherwise clip it or paint over it.
  const openTip = (e: SyntheticEvent<HTMLElement>) => {
    const el = e.currentTarget
    setTip((current) => current ?? { style: position(el), pinned: false })
  }
  const closeUnpinnedTip = () => setTip((current) => (current?.pinned ? current : null))

  let tipContent
  if (rescoreMode) {
    tipContent = running ? (
      <>
        <strong>Re-evaluating…</strong>
        <span>Scoring this job against your updated career.</span>
      </>
    ) : error ? (
      <>
        <strong>Re-evaluation failed</strong>
        <span>{error}</span>
        <span className="relevance-tip-action">Click to try again</span>
      </>
    ) : (
      <>
        <strong>Career updated</strong>
        <span>This score is based on your previous work history.</span>
        <span className="relevance-tip-action">Click to re-evaluate now</span>
      </>
    )
  } else {
    tipContent = (
      <>
        <strong>{score}</strong>
        {basis && <span className="relevance-tip-basis">{excluded ? basis : `${basis} · set in Personal details`}</span>}
        {explained ? (
          <MagpieSays compact bare className="relevance-tip-says">
            <span className="relevance-tip-explanation">{explained}</span>
          </MagpieSays>
        ) : running ? (
          <MagpieSays compact bare className="relevance-tip-says">
            <span className="relevance-tip-loading">Working out why this job scored like this…</span>
          </MagpieSays>
        ) : error ? (
          <>
            <span className="relevance-tip-error">Could not explain the score: {error}</span>
            <span className="relevance-tip-action">Click to try again</span>
          </>
        ) : llm.available ? (
          <span className="relevance-tip-action">Click to see why</span>
        ) : (
          <span className="relevance-tip-error">{llm.message}</span>
        )}
      </>
    )
  }

  const tipClasses = ['relevance-tip']
  if (explainMode) tipClasses.push('wide')
  if (error && !explained) tipClasses.push('failed')
  if (retryable) tipClasses.push('retry')
  const busy = running && rescoreMode

  return (
    <span
      ref={wrapperRef}
      role="button"
      tabIndex={busy ? -1 : 0}
      className={error && rescoreMode ? 'relevance-rescore failed' : 'relevance-rescore'}
      onClick={activate}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') activate(e)
      }}
      onMouseEnter={openTip}
      onMouseLeave={closeUnpinnedTip}
      onFocus={openTip}
      onBlur={() => setTip(null)}
      aria-disabled={busy}
      aria-busy={running}
      aria-expanded={explainMode ? tipPinned : undefined}
      aria-describedby={tip ? tipId : undefined}
      aria-label={
        rescoreMode
          ? running
            ? 'Re-evaluating the job'
            : 'Re-evaluate the job against your updated career'
          : `${withBasis(score)}. Explain this score`
      }
    >
      {meter}
      {tip &&
        createPortal(
          <span
            ref={tipRef}
            className={tipClasses.join(' ')}
            role="tooltip"
            id={tipId}
            style={tip.style}
            aria-live={explainMode ? 'polite' : undefined}
            // Only a failed explanation's popup takes clicks (`.retry`): it retries. Keep the
            // focus on the meter so its blur does not close the popup, and stop the click
            // here: React bubbles it through the portal to the meter's own handler.
            onMouseDown={retryable ? (e) => e.preventDefault() : undefined}
            onClick={
              retryable
                ? (e) => {
                    e.stopPropagation()
                    explain()
                  }
                : undefined
            }
          >
            {tipContent}
          </span>,
          document.body,
        )}
    </span>
  )
}
