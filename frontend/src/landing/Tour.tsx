import { type CSSProperties, type KeyboardEvent, type ReactNode, type RefObject, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Pause, Play } from 'lucide-react'
import { CLIPS, type ClipFiles, type Recording } from './clips/index.ts'

/** One part of Pica on the tour: a sentence that sells it, a paragraph that explains it, its clip. */
type Feature = {
  key: string
  /** Its tab: a word or two. */
  tab: string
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
    tab: 'Start',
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
    label: 'A CV is dropped on an empty My Career and read into a timeline of positions, education and a certificate.',
  },
  {
    key: 'jobs',
    tab: 'Find',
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
    caption: 'Jobs: new listings, scored as they arrive',
    path: 'jobs',
    clip: CLIPS.jobs,
    label:
      'New listings ride into the top bar as the magpie scores them one by one, then land in the jobs inbox: a score’s reasons, then swiping through them.',
  },
  {
    key: 'cv',
    tab: 'Apply',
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
      'An application’s CV: a position’s tailored text beside the work history it came from, a timeline where an overlapping role is trimmed and another dropped, then the headline rewritten and the CV regenerated.',
  },
  {
    key: 'tracking',
    tab: 'Track',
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
    caption: 'Applications, their rounds, and the offers they lead to',
    path: 'applications',
    clip: CLIPS.tracking,
    label:
      'An interview round is added and marked as held, the application is moved to Offer from its status pill with a burst of confetti, and the Offers page weighs it against another offer, with an AI career-growth recommendation for each.',
  },
  {
    key: 'journal',
    tab: 'Grow',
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
    label:
      'On the dashboard, two suggested prompts and a typed line are logged as a journal note; the full journal then shows it on the position and in that month’s summary, written again with it.',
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
function Clip({ clip, label, active }: { clip: Recording; label: string; active: boolean }) {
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

/** How far, at most, a clip turns toward the pointer, in degrees. */
const TILT = 4

/**
 * Turns the clips a little in 3D toward a mouse over them, and back flat once it leaves. Written
 * straight to CSS variables on the screens, a frame at a time; skipped on touch and with reduced motion.
 */
function useTilt(screens: RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const el = screens.current
    if (!el || reducedMotion() || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return
    let frame = 0
    const set = (x: number, y: number) => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        el.style.setProperty('--tilt-x', `${(-y * TILT).toFixed(2)}deg`)
        el.style.setProperty('--tilt-y', `${(x * TILT).toFixed(2)}deg`)
      })
    }
    const move = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      const r = el.getBoundingClientRect()
      set(((e.clientX - r.left) / r.width) * 2 - 1, ((e.clientY - r.top) / r.height) * 2 - 1)
    }
    const leave = () => set(0, 0)
    el.addEventListener('pointermove', move)
    el.addEventListener('pointerleave', leave)
    return () => {
      el.removeEventListener('pointermove', move)
      el.removeEventListener('pointerleave', leave)
      cancelAnimationFrame(frame)
    }
  }, [screens])
}

/** The pinned tour's scroll: the page offset where its stage pins, and how far it scrolls pinned. */
function span(track: HTMLElement | null, stage: HTMLElement | null) {
  if (!track || !stage) return null
  const top = parseFloat(getComputedStyle(stage).top) || 0
  return { start: window.scrollY + track.getBoundingClientRect().top - top, range: track.offsetHeight - stage.offsetHeight }
}

/**
 * The five features, one at a time: tabs along the top, the current feature's words on the left,
 * and its clip on the right. Going on, the shown clip lifts off to the left and the next comes
 * forward from the right; going back runs the same in reverse. On a large screen the tour pins
 * under the bar, its tabs showing once it has, and the page's scroll moves through the features,
 * each holding for a stretch of scrolling. Any feature can be opened straight away from the tabs,
 * there and on small screens alike. A clip recorded in both themes plays the one the page shows.
 */
export function Tour({ mode }: { mode: 'dark' | 'light' }) {
  const pinned = useMedia(PIN_QUERY)
  const [active, setActive] = useState(0)
  /** Pinned: whether the page has scrolled to the tour, so its tabs show. */
  const [arrived, setArrived] = useState(false)
  const track = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const screens = useRef<HTMLDivElement>(null)
  const tabs = useRef<(HTMLButtonElement | null)[]>([])
  const count = FEATURES.length
  useTilt(screens)

  useEffect(() => {
    const el = track.current
    if (!pinned || !el) return
    let frame = 0
    const update = () => {
      frame = 0
      const s = span(el, stage.current)
      if (!s || s.range <= 0) return
      setArrived(window.scrollY >= s.start - 2)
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

  /** Opens feature `i`. Pinned, by scrolling to the middle of its stretch, so scroll and tabs agree. */
  const show = (i: number) => {
    const s = pinned ? span(track.current, stage.current) : null
    if (s && s.range > 0) window.scrollTo({ top: s.start + ((i + 0.5) / count) * s.range, behavior: 'instant' })
    setActive(i)
  }

  const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const next = (active + step + count) % count
    show(next)
    tabs.current[next]?.focus()
  }

  /** Where clip `i` waits: off to the left once passed, in front while shown, off to the right to come. */
  const place = (i: number) => (i < active ? ' passed' : i === active ? ' front' : ' coming')

  return (
    <div
      ref={track}
      className={`landing-tour${pinned ? ' pinned' : ''}${arrived ? ' arrived' : ''}`}
      style={{ '--count': count } as CSSProperties}
    >
      <div ref={stage} className="landing-tour-stage">
        <div className="landing-tabs landing-tour-tabs" role="tablist" aria-label="How it works" onKeyDown={onTabKey}>
          {FEATURES.map((f, i) => (
            <button
              key={f.key}
              ref={(b) => {
                tabs.current[i] = b
              }}
              type="button"
              role="tab"
              id={`tour-tab-${f.key}`}
              aria-controls="tour-panel"
              aria-selected={i === active}
              tabIndex={i === active ? 0 : -1}
              onClick={() => show(i)}
            >
              {f.tab}
            </button>
          ))}
        </div>

        <div
          id="tour-panel"
          role="tabpanel"
          aria-labelledby={`tour-tab-${FEATURES[active].key}`}
          className="landing-tour-words"
        >
          {FEATURES.map((f, i) => (
            <div key={f.key} className={`landing-tour-word${i === active ? ' front' : ''}`} inert={i !== active}>
              {f.eyebrow && <small>{f.eyebrow}</small>}
              <h3>{f.title}</h3>
              <p>{f.body}</p>
            </div>
          ))}
        </div>

        <div ref={screens} className="landing-tour-screens">
          {FEATURES.map((f, i) => {
            const light = mode === 'light' ? f.clip.light : undefined
            const clip = light ?? f.clip
            return (
              <figure
                key={f.key}
                className={`landing-stage landing-tour-screen${place(i)}${light ? ' light-clip' : ''}`}
                inert={i !== active}
              >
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
                  {/* Keyed by its recording: a theme switch loads the other one afresh */}
                  <Clip key={clip.webm} clip={clip} label={f.label} active={i === active} />
                </div>
                <figcaption>{f.caption}</figcaption>
              </figure>
            )
          })}
        </div>
      </div>
    </div>
  )
}
