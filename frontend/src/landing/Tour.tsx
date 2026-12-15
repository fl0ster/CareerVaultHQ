import { type CSSProperties, type ReactNode, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Pause, Play } from 'lucide-react'
import { CLIPS, type ClipFiles } from './clips/index.ts'

/** One part of Pica on the tour: a sentence that sells it, a paragraph that explains it, its clip. */
type Feature = {
  key: string
  eyebrow?: string
  title: ReactNode
  body: ReactNode
  caption: string
  /** Where the clip was recorded, shown in the window's address bar. */
  path: string
  clip: ClipFiles
  /** What the clip shows, for screen readers. */
  label: string
}

const FEATURES: Feature[] = [
  {
    key: 'import',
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
    path: 'work-history',
    clip: CLIPS.import,
    label: 'A CV is uploaded and read into a career timeline of positions, education and a certificate.',
  },
  {
    key: 'jobs',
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
    path: 'jobs',
    clip: CLIPS.jobs,
    label: 'The jobs inbox: a score’s reasons, the job-matching settings, then swiping through listings.',
  },
  {
    key: 'cv',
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
    path: 'applications',
    clip: CLIPS.cv,
    label:
      'An application’s CV: the positions picked for the job, the tailored text beside the work history it came from, and a position moved to condensed.',
  },
  {
    key: 'tracking',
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
    path: 'applications',
    clip: CLIPS.tracking,
    label: 'Applications by status, an interview round marked as held, and a rejection the Gmail monitor recorded.',
  },
  {
    key: 'journal',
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
    path: 'employment',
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

/**
 * The five features, one at a time: a stepper down the left, the current step open on its words,
 * and its clip beside it. On a large screen the tour pins under the bar and the page's scroll
 * moves down the steps, each holding for a stretch of scrolling. Any step can be opened straight
 * away from the stepper, there and on small screens alike.
 */
export function Tour() {
  const pinned = useMedia(PIN_QUERY)
  const [active, setActive] = useState(0)
  const track = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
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

  /** Opens step `i`. Pinned, by scrolling to the middle of its stretch, so scroll and stepper agree. */
  const show = (i: number) => {
    const s = pinned ? span(track.current, stage.current) : null
    if (s && s.range > 0) window.scrollTo({ top: s.start + ((i + 0.5) / count) * s.range, behavior: 'instant' })
    setActive(i)
  }

  const state = (i: number) => (i === active ? ' active' : i < active ? ' seen' : '')

  return (
    <div
      ref={track}
      className={`landing-tour${pinned ? ' pinned' : ''}`}
      style={{ '--count': count } as CSSProperties}
    >
      <div ref={stage} className="landing-tour-stage">
        <ol className="landing-tour-steps">
          {FEATURES.map((f, i) => (
            <li key={f.key} className={`landing-tour-step${state(i)}`}>
              <span className="landing-tour-disc" aria-hidden="true">
                {i + 1}
              </span>
              <h3>
                <button
                  type="button"
                  aria-expanded={i === active}
                  aria-controls={`tour-more-${f.key}`}
                  onClick={() => show(i)}
                >
                  {f.eyebrow && <small>{f.eyebrow}</small>}
                  <span>{f.title}</span>
                </button>
              </h3>
              <div id={`tour-more-${f.key}`} className="landing-tour-more" inert={i !== active}>
                <div>
                  <p>{f.body}</p>
                </div>
              </div>
            </li>
          ))}
        </ol>

        <div className="landing-tour-screens">
          {FEATURES.map((f, i) => (
            <figure key={f.key} className={`landing-stage landing-tour-screen${state(i)}`} inert={i !== active}>
              <div className="landing-stage-ground">
                <div className="landing-browser" aria-hidden="true">
                  <span className="landing-browser-dots">
                    <i />
                    <i />
                    <i />
                  </span>
                  <span className="landing-browser-url">
                    <span>localhost:8000</span>/app#/{f.path}
                  </span>
                </div>
                <Clip clip={f.clip} label={f.label} active={i === active} />
              </div>
              <figcaption>{f.caption}</figcaption>
            </figure>
          ))}
        </div>
      </div>
    </div>
  )
}
