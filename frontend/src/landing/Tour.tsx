import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Pause, Play } from 'lucide-react'
import { CLIPS, type ClipFiles } from './clips/index.ts'

/** One part of Pica on the tour: a sentence that sells it, a paragraph that explains it, its clip. */
type Feature = {
  key: string
  /** The tab's name for it: a few words. */
  tab: string
  eyebrow?: string
  title: ReactNode
  body: ReactNode
  caption: string
  clip: ClipFiles
  /** What the clip shows, for screen readers. */
  label: string
}

const FEATURES: Feature[] = [
  {
    key: 'import',
    tab: 'Your CV, read in',
    title: (
      <>
        Start from the CV <mark>you already have</mark>.
      </>
    ),
    body: (
      <>
        Drop in your CV and Pica reads it into your work history: every position and what you did there, your
        education and certificates. You check it once, and day one isn’t a blank page.
      </>
    ),
    caption: 'Setup: your CV, read into My Career',
    clip: CLIPS.import,
    label: 'A CV is uploaded and read into a career timeline of positions, education and a certificate.',
  },
  {
    key: 'jobs',
    tab: 'Scored jobs',
    title: (
      <>
        Jobs come to you, <mark>already scored</mark>.
      </>
    ),
    body: (
      <>
        Pica gathers listings from job boards and scores each one against your history and your goals: how far you
        want to stretch, how you like to work, where you live. Every score comes with its reasons. Keep what’s worth
        a look and pass on the rest.
      </>
    ),
    caption: 'Jobs: scored listings, and the goals behind the scores',
    clip: CLIPS.jobs,
    label: 'The jobs inbox: a score’s reasons, the job-matching settings, then swiping through listings.',
  },
  {
    key: 'cv',
    tab: 'Tailored CVs',
    title: (
      <>
        A CV for every role, <mark>never made up</mark>.
      </>
    ),
    body: (
      <>
        For each application Pica picks the positions that fit the listing, tailors their wording and condenses the
        rest. Move any of them, rewrite any line, and see each one next to the work history it came from. Nothing is
        invented: if it isn’t in your history, it isn’t in your CV.
      </>
    ),
    caption: 'Applications: the CV picked for one listing',
    clip: CLIPS.cv,
    label:
      'An application’s CV: the positions picked for the job, the tailored text beside the work history it came from, and a position moved to condensed.',
  },
  {
    key: 'tracking',
    tab: 'Applications',
    title: (
      <>
        Every application, <mark>followed to an offer</mark>.
      </>
    ),
    body: (
      <>
        The interview stages a listing describes become your application’s rounds, so you always know what’s next.
        Connect Gmail if you like: Pica spots rejection mails and marks their applications for you.
      </>
    ),
    caption: 'Applications, their rounds, and the Gmail monitor',
    clip: CLIPS.tracking,
    label: 'Applications by status, an interview round marked as held, and a rejection the Gmail monitor recorded.',
  },
  {
    key: 'journal',
    tab: 'Journal',
    eyebrow: 'Once you land it',
    title: (
      <>
        Keep your record <mark>growing</mark>.
      </>
    ),
    body: (
      <>
        In the new job, log what you did in a line or two. Pica sums up each month and keeps the position’s
        description in your work history current, so your next search starts with everything already written down.
      </>
    ),
    caption: 'Journal: notes, summed up month by month',
    clip: CLIPS.journal,
    label: 'A journal note is logged and appears in that month’s summary and the role’s description.',
  },
]

/**
 * Wide and tall enough for a feature's words and its clip to share one screen: there the tour
 * pins, and scrolling moves through the features. Elsewhere the tabs alone switch them.
 */
const PIN_QUERY = '(min-width: 901px) and (min-height: 640px)'

function useMedia(query: string) {
  return useSyncExternalStore(
    (change) => {
      const list = window.matchMedia(query)
      list.addEventListener('change', change)
      return () => list.removeEventListener('change', change)
    },
    () => window.matchMedia(query).matches,
  )
}

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** Clips start a little before they scroll into view, so they are playing once they are seen. */
const CLIP_MARGIN = '25% 0px'

/**
 * A recording of the real app (on demo data), muted and on a loop like a GIF. It plays only while
 * its feature is the one shown and the tour is near the screen, from the start each time it is
 * shown. A button pauses it; with reduced motion it starts paused on its poster. Nothing loads
 * until it is first shown.
 */
function Clip({ clip, label, active }: { clip: ClipFiles; label: string; active: boolean }) {
  const video = useRef<HTMLVideoElement>(null)
  const [stopped, setStopped] = useState(reducedMotion)
  const [near, setNear] = useState(false)

  useEffect(() => {
    const el = video.current
    if (!el) return
    const watch = new IntersectionObserver(([entry]) => setNear(entry.isIntersecting), { rootMargin: CLIP_MARGIN })
    watch.observe(el)
    return () => watch.disconnect()
  }, [])

  // Shown again: from the start, so each feature opens on its first frame
  useEffect(() => {
    const el = video.current
    if (el && active && el.readyState > 0) el.currentTime = 0
  }, [active])

  useEffect(() => {
    const el = video.current
    if (!el) return
    if (active && near && !stopped) el.play().catch(() => setStopped(true))
    else el.pause()
  }, [active, near, stopped])

  return (
    <div className="landing-clip">
      <video ref={video} muted loop playsInline preload="none" poster={clip.poster} aria-label={label}>
        <source src={clip.webm} type='video/webm; codecs="vp9"' />
        <source src={clip.mp4} type="video/mp4" />
      </video>
      <button
        type="button"
        className="landing-clip-toggle"
        onClick={() => setStopped((s) => !s)}
        aria-label={stopped ? 'Play the clip' : 'Pause the clip'}
        title={stopped ? 'Play' : 'Pause'}
      >
        {stopped ? <Play size={16} fill="currentColor" /> : <Pause size={16} fill="currentColor" />}
      </button>
    </div>
  )
}

/** The pinned tour's scroll: the page offset where its stage pins, and how far it scrolls pinned. */
function span(track: HTMLElement | null, stage: HTMLElement | null) {
  if (!track || !stage) return null
  const top = parseFloat(getComputedStyle(stage).top) || 0
  return { start: window.scrollY + track.getBoundingClientRect().top - top, range: track.offsetHeight - stage.offsetHeight }
}

const pad = (n: number) => String(n).padStart(2, '0')

/**
 * The five features, one at a time. On a large screen the tour pins under the bar and the page's
 * scroll moves through it: each feature holds for a stretch of scrolling, then gives way to the
 * next (Tour writes `--tour-p`, 0 to 1 through the whole tour, for the progress line). The tabs
 * show every feature at once and jump straight to any of them, there and on small screens alike.
 */
export function Tour() {
  const pinned = useMedia(PIN_QUERY)
  const [active, setActive] = useState(0)
  const track = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])
  const count = FEATURES.length

  useEffect(() => {
    const el = track.current
    if (!pinned || !el) return
    let frame = 0
    const update = () => {
      frame = 0
      const s = span(el, stage.current)
      if (!s || s.range <= 0) return
      const p = Math.min(1, Math.max(0, (window.scrollY - s.start) / s.range))
      el.style.setProperty('--tour-p', p.toFixed(4))
      setActive(Math.min(count - 1, Math.floor(p * count)))
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(update)
    }
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    schedule()
    return () => {
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      cancelAnimationFrame(frame)
    }
  }, [pinned, count])

  /** Shows feature `i`. Pinned, by scrolling to the middle of its stretch, so scroll and tabs agree. */
  const show = (i: number) => {
    const s = pinned ? span(track.current, stage.current) : null
    if (s && s.range > 0) window.scrollTo({ top: s.start + ((i + 0.5) / count) * s.range, behavior: 'instant' })
    setActive(i)
  }

  const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
    const to = e.key === 'Home' ? 0 : e.key === 'End' ? count - 1 : step ? (active + step + count) % count : null
    if (to === null) return
    e.preventDefault()
    show(to)
    tabs.current[to]?.focus()
  }

  return (
    <div
      ref={track}
      className={`landing-tour${pinned ? ' pinned' : ''}`}
      style={{ '--count': count } as CSSProperties}
    >
      <div ref={stage} className="landing-tour-stage">
        <div className="landing-tour-tabs" role="tablist" aria-label="Features" onKeyDown={onTabKey}>
          {FEATURES.map((f, i) => (
            <button
              key={f.key}
              ref={(b) => {
                tabs.current[i] = b
              }}
              type="button"
              role="tab"
              id={`tour-tab-${f.key}`}
              aria-controls={`tour-panel-${f.key}`}
              aria-selected={i === active}
              tabIndex={i === active ? 0 : -1}
              className={i < active ? 'seen' : undefined}
              onClick={() => show(i)}
            >
              <i>{i + 1}</i>
              {f.tab}
            </button>
          ))}
        </div>
        <span className="landing-tour-progress" aria-hidden="true" />

        <div className="landing-tour-panels">
          {FEATURES.map((f, i) => (
            <div
              key={f.key}
              role="tabpanel"
              id={`tour-panel-${f.key}`}
              aria-labelledby={`tour-tab-${f.key}`}
              className={`landing-tour-panel${i === active ? ' active' : ''}`}
              inert={i !== active}
            >
              <div className="landing-tour-copy">
                <p className="landing-tour-count">
                  {pad(i + 1)} <span>/ {pad(count)}</span>
                  {f.eyebrow && <b>{f.eyebrow}</b>}
                </p>
                <h3>{f.title}</h3>
                <p>{f.body}</p>
              </div>
              <figure className="landing-stage">
                <div className="landing-stage-ground">
                  <Clip clip={f.clip} label={f.label} active={i === active} />
                </div>
                <figcaption>{f.caption}</figcaption>
              </figure>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
