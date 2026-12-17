import { type PointerEvent, type ReactNode, type RefObject, useEffect, useRef, useState } from 'react'
import {
  Check,
  ChevronDown,
  Coins,
  Code,
  Cpu,
  Feather,
  FileJson,
  HardDrive,
  Link2,
  LockKeyhole,
  Mail,
  Rss,
  Scale,
  Tags,
} from 'lucide-react'
import { APP, LOGIN, SIGNUP } from '../auth/path.ts'
import { PathLink } from '../auth/PathLink.tsx'
import sky1280 from './art/sky-1280.webp'
import sky2560 from './art/sky-2560.webp'
import forest1280 from './art/forest-1280.webp'
import forest2560 from './art/forest-2560.webp'
import magpie720 from './art/magpie-720.webp'
import magpie1440 from './art/magpie-1440.webp'
import foliage1280 from './art/foliage-1280.webp'
import foliage2560 from './art/foliage-2560.webp'
import skyLight1280 from './art/sky-light-1280.webp'
import skyLight2560 from './art/sky-light-2560.webp'
import forestLight1280 from './art/forest-light-1280.webp'
import forestLight2560 from './art/forest-light-2560.webp'
import foliageLight1280 from './art/foliage-light-1280.webp'
import foliageLight2560 from './art/foliage-light-2560.webp'
import ThemeSwitch from '../shell/ThemeSwitch.tsx'
import { canRevealTheme, usePrefersDark, useTheme } from '../shell/useTheme.ts'
import { DISCORD_URL, GITHUB_URL } from './links.ts'
import { OutLink } from './OutLink.tsx'
import { Privacy } from './Privacy.tsx'
import { Tour } from './Tour.tsx'
import './landing.css'

/** The painted scene for each theme: Sunset's golden hour, Sunrise's bright morning. The magpie is the same in both. */
const SCENES = {
  dark: {
    sky: [sky1280, sky2560],
    forest: [forest1280, forest2560],
    foliage: [foliage1280, foliage2560],
  },
  light: {
    sky: [skyLight1280, skyLight2560],
    forest: [forestLight1280, forestLight2560],
    foliage: [foliageLight1280, foliageLight2560],
  },
} as const
type Mode = keyof typeof SCENES

/** The small size of each of a scene's layers: what has to decode before it shows. */
const layersOf = (mode: Mode) => [SCENES[mode].sky[0], SCENES[mode].forest[0], magpie720, SCENES[mode].foliage[0]]

/** A layer's `src` and `srcSet`, both widths, at full screen width. */
const layer = ([small, large]: readonly [string, string]) => ({
  src: small,
  srcSet: `${small} 1280w, ${large} 2560w`,
  sizes: '100vw',
})

/** How far the page has scrolled past the hero (a screen tall, at least 600px): 0 at the top, 1 once past. */
const leaving = (box: DOMRect) => -box.top / Math.max(window.innerHeight, 600)
/** How far a scene has come into view from the bottom: 0 while below the fold, 1 once whole. */
const arriving = (box: DOMRect) => (window.innerHeight - box.top) / box.height

/**
 * A scene's scroll progress, 0 to 1, as `--p` on `ref`: its layers move at their own speeds
 * against the page. Runs only while the scene is on screen, and not at all with reduced motion.
 */
function useScrollProgress(ref: RefObject<HTMLElement | null>, progress: (box: DOMRect) => number) {
  useEffect(() => {
    const el = ref.current
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    let visible = true
    const update = () => {
      frame = 0
      const p = Math.min(1, Math.max(0, progress(el.getBoundingClientRect())))
      el.style.setProperty('--p', p.toFixed(4))
    }
    const schedule = () => {
      if (visible && !frame) frame = requestAnimationFrame(update)
    }
    const watch = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting
      schedule()
    })
    watch.observe(el)
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    update()
    return () => {
      watch.disconnect()
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      cancelAnimationFrame(frame)
    }
  }, [ref, progress])
}

/** Whether a list of images has decoded (every one tried, loaded or not). */
const decode = (srcs: string[]) =>
  Promise.allSettled(
    srcs.map((src) => {
      const img = new Image()
      img.src = src
      return img.decode()
    }),
  )

/** True once every layer of the first scene has decoded, so it fades in whole instead of layer by layer. */
function useLayersReady(mode: Mode) {
  const [ready, setReady] = useState(false)
  const first = useRef(mode)
  useEffect(() => {
    let live = true
    decode(layersOf(first.current)).then(() => live && setReady(true))
    return () => {
      live = false
    }
  }, [])
  return ready
}

const MODES: Mode[] = ['dark', 'light']

/**
 * One theme's scene: its layers and the overlays painted over them, stacked with the other
 * theme's so a theme switch cross-fades the two. The scene not shown is only put in once the
 * first has loaded, so it doesn't hold up the first paint.
 */
function Scenes({ mode, ready, children }: { mode: Mode; ready: boolean; children: (scene: Mode) => ReactNode }) {
  return MODES.filter((m) => m === mode || ready).map((m) => (
    <div key={m} className={`landing-scene ${m}${m === mode ? ' shown' : ''}`} aria-hidden="true">
      {children(m)}
    </div>
  ))
}

/** How far down, in pixels, the page scrolls before the bar takes its blurred ground. */
const SCROLLED_AT = 120

/** True once the page has scrolled a little way down, not at the first nudge. */
function useScrolled() {
  const [scrolled, setScrolled] = useState(() => window.scrollY > SCROLLED_AT)
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > SCROLLED_AT)
    window.addEventListener('scroll', update, { passive: true })
    return () => window.removeEventListener('scroll', update)
  }, [])
  return scrolled
}

/** The bar's links, in page order, by the id of the section each one jumps to. */
const SECTIONS = [
  { id: 'how-it-works', label: 'How it works' },
  { id: 'privacy', label: 'Privacy' },
  { id: 'features', label: 'Features' },
] as const

/**
 * Which of SECTIONS the reader is in: the one crossing a line a third of the way down the
 * viewport, or none above the first and past the last.
 */
function useCurrentSection() {
  const [current, setCurrent] = useState<string | null>(null)
  useEffect(() => {
    const update = () => {
      const line = window.innerHeight / 3
      const hit = SECTIONS.find(({ id }) => {
        const rect = document.getElementById(id)?.getBoundingClientRect()
        return rect !== undefined && rect.top <= line && rect.bottom > line
      })
      setCurrent(hit?.id ?? null)
    }
    update()
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [])
  return current
}

/**
 * The page's theme: the app's own setting (`cv-theme`, shared with the app's switch), so the
 * page shows as the app will. `mode` is the one showing: Match system resolves to the OS's.
 */
function useLandingTheme() {
  const [theme, setTheme] = useTheme()
  const prefersDark = usePrefersDark()
  const mode: Mode = theme === 'system' ? (prefersDark ? 'dark' : 'light') : theme
  return { theme, setTheme, mode }
}

/** The white magpie, drawn in the text's colour so it reads on either theme. */
function Logo({ className = 'landing-logo' }: { className?: string }) {
  return <span className={className} aria-hidden="true" />
}

function GithubMark() {
  return (
    <svg viewBox="0 0 16 16" width="20" height="20" aria-hidden="true" fill="currentColor">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
    </svg>
  )
}

function DiscordMark() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="currentColor">
      <path d="M20.32 4.37a19.8 19.8 0 0 0-4.89-1.52.07.07 0 0 0-.08.04c-.21.38-.44.87-.61 1.25a18.27 18.27 0 0 0-5.49 0 12.64 12.64 0 0 0-.62-1.25.08.08 0 0 0-.08-.04 19.74 19.74 0 0 0-4.89 1.52.07.07 0 0 0-.03.03C.53 9.05-.32 13.58.1 18.06a.08.08 0 0 0 .03.06 19.9 19.9 0 0 0 5.99 3.03.08.08 0 0 0 .08-.03c.46-.63.87-1.3 1.23-1.99a.08.08 0 0 0-.04-.11 13.1 13.1 0 0 1-1.87-.89.08.08 0 0 1-.01-.13c.13-.09.25-.19.37-.29a.07.07 0 0 1 .08-.01c3.93 1.79 8.18 1.79 12.07 0a.07.07 0 0 1 .08.01c.12.1.25.2.37.29a.08.08 0 0 1-.01.13c-.6.35-1.22.64-1.87.89a.08.08 0 0 0-.04.11c.36.7.77 1.36 1.22 1.99a.08.08 0 0 0 .08.03 19.84 19.84 0 0 0 6-3.03.08.08 0 0 0 .03-.06c.5-5.18-.84-9.67-3.55-13.66a.06.06 0 0 0-.03-.03ZM8.02 15.33c-1.18 0-2.16-1.09-2.16-2.42 0-1.33.96-2.42 2.16-2.42 1.21 0 2.18 1.1 2.16 2.42 0 1.33-.96 2.42-2.16 2.42Zm7.97 0c-1.18 0-2.16-1.09-2.16-2.42 0-1.33.96-2.42 2.16-2.42 1.21 0 2.18 1.1 2.16 2.42 0 1.33-.95 2.42-2.16 2.42Z" />
    </svg>
  )
}

/** The account actions: a way back into the app when signed in, otherwise sign-up and sign-in. */
function AccountActions({ signedIn, hero = false }: { signedIn: boolean; hero?: boolean }) {
  if (signedIn) {
    return (
      <PathLink to={APP} className="button primary">
        Open Pica
      </PathLink>
    )
  }
  return [
    <PathLink key="create" to={SIGNUP} className="button primary">
      Start for Free
    </PathLink>,
    hero ? (
      <a key="look-inside" href="#how-it-works" className="button secondary">
        Look inside
      </a>
    ) : (
      <PathLink key="sign-in" to={LOGIN} className="button secondary">
        Sign In
      </PathLink>
    ),
  ]
}

/** One box of the features bento: an optional little picture, then its title and a line or two. */
function Tile({
  size,
  icon: Icon,
  title,
  picture,
  selfHosted = false,
  children,
}: {
  size: 'md' | 'sm'
  icon: typeof Tags
  title: string
  picture?: ReactNode
  /** Only for those who host Pica themselves: set on the ink ground, with a label saying so. */
  selfHosted?: boolean
  children: ReactNode
}) {
  return (
    <li className={`bento-tile ${size}${selfHosted ? ' selfhosted' : ''}`}>
      {selfHosted && <span className="bento-label">Self-hosted</span>}
      {picture && (
        <div className="bento-picture" aria-hidden="true">
          {picture}
        </div>
      )}
      <h3>
        <Icon size={18} aria-hidden="true" /> {title}
      </h3>
      <p>{children}</p>
    </li>
  )
}

/**
 * Gives the bento tile under the pointer the pointer's position in its own box, as `--mx` and
 * `--my`, so it can light the spot under the pointer. The glow itself is CSS, clipped to the tile.
 */
function lightTile(event: PointerEvent<HTMLUListElement>) {
  if (event.pointerType !== 'mouse' || !(event.target instanceof Element)) return
  const tile = event.target.closest<HTMLElement>('.bento-tile')
  if (!tile) return
  const box = tile.getBoundingClientRect()
  tile.style.setProperty('--mx', `${event.clientX - box.left}px`)
  tile.style.setProperty('--my', `${event.clientY - box.top}px`)
}

/** What the privacy box promises, one line each. */
/** Set once the visitor has opened the self-host instructions, so the self-hosted features stay on later visits. */
const EXPLORED_KEY = 'pica-landing-selfhost'

/**
 * Whether the visitor has opened the self-host instructions, on this visit or an earlier one,
 * and a way to note that they have.
 */
function useSelfHostExplored() {
  const [explored, setExplored] = useState(() => {
    try {
      return localStorage.getItem(EXPLORED_KEY) === '1'
    } catch {
      return false
    }
  })
  const explore = () => {
    setExplored(true)
    try {
      localStorage.setItem(EXPLORED_KEY, '1')
    } catch {
      // Private browsing: remembered for this visit only
    }
  }
  return [explored, explore] as const
}

const PROMISES = [
  'Every account is walled off in the database itself.',
  'No ads, no trackers, and your record is never sold.',
  'The job feed only brings public listings in.',
]

/**
 * The public page of the managed service: what Pica is, for people deciding whether to use it.
 * Makes no calls of its own. Signed in (on /about) it offers the way back into the app instead
 * of sign-in. Follows the app's theme, with the app's own switch in the hero's corner. Dark: a painted golden-hour
 * hero, the Sunset ground, and the same forest again at nightfall under the footer. Light: the
 * same scene on a bright morning, the Sunrise ground, and the forest in daylight under the footer.
 */
export default function Landing({ signedIn }: { signedIn: boolean }) {
  const { theme, setTheme, mode } = useLandingTheme()
  const scenery = useRef<HTMLDivElement>(null)
  const night = useRef<HTMLDivElement>(null)
  useScrollProgress(scenery, leaving)
  useScrollProgress(night, arriving)
  const ready = useLayersReady(mode)
  // Set on the first switch without the reveal below: from then the scenes cross-fade as they change
  const [switched, setSwitched] = useState(false)
  const changeTheme = (next: typeof theme) => {
    if (!canRevealTheme()) setSwitched(true)
    setTheme(next)
  }
  const scrolled = useScrolled()
  const current = useCurrentSection()
  const [explored, explore] = useSelfHostExplored()
  const openSelfHost = useRef<(() => void) | null>(null)

  return (
    <div className={`landing ${mode}${switched ? ' switched' : ''}`}>
      <header className={`landing-bar${scrolled ? ' scrolled' : ''}`}>
        <div className="landing-bar-inner">
          <a href="#" className="landing-brand" aria-label="Pica, back to the top">
            <Logo />
            <span>Pica</span>
          </a>
          <nav className="landing-bar-sections" aria-label="On this page">
            {SECTIONS.map(({ id, label }) => (
              <a key={id} href={`#${id}`} aria-current={current === id ? 'location' : undefined}>
                {label}
              </a>
            ))}
          </nav>
          <div className="landing-bar-account">
            {signedIn ? (
              <PathLink to={APP} className="button primary">
                Open Pica
              </PathLink>
            ) : (
              <>
                <PathLink to={LOGIN} className="button secondary">
                  Sign In
                </PathLink>
                <PathLink to={SIGNUP} className="button primary">
                  Create account
                </PathLink>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        {/* The hero's painted scene stays put behind the hero and the features: the words and the
            magpie scroll away over it, the near leaves fall away, and dusk deepens for the tour */}
        <div ref={scenery} className={`landing-scenery${ready ? ' ready' : ''}`}>
          <div className="landing-backdrop" aria-hidden="true">
            <div>
              <Scenes mode={mode} ready={ready}>
                {(m) => (
                  <>
                    <img className="landing-layer sky" {...layer(SCENES[m].sky)} alt="" fetchPriority="high" />
                    <img className="landing-layer forest" {...layer(SCENES[m].forest)} alt="" />
                    <img className="landing-layer foliage" {...layer(SCENES[m].foliage)} alt="" />
                    <div className="landing-dusk" />
                    <div className="landing-shade" />
                  </>
                )}
              </Scenes>
            </div>
          </div>

          <div className="landing-hero">
            <section className="landing-intro" aria-labelledby="landing-title">
              <img
                className="landing-magpie"
                src={magpie720}
                srcSet={`${magpie720} 720w, ${magpie1440} 1440w`}
                sizes="(max-width: 700px) 70vw, 34vw"
                alt=""
                aria-hidden="true"
              />
              <p className="landing-eyebrow">Your career CRM</p>
              <h1 id="landing-title">
                Collect. Track. <mark>Land.</mark>
              </h1>
              <p className="landing-lede">
                A private home for your career. Score every listing against your goals, tailor a CV to each role
                from your real history, and track every application to an offer.
              </p>
              <div className="landing-cta">
                <AccountActions signedIn={signedIn} hero />
              </div>
            </section>
            <a href="#how-it-works" className="landing-scroll-hint" aria-label="Scroll to see it work">
              <ChevronDown size={18} aria-hidden="true" />
            </a>
            {/* The app's own theme switch, where the app keeps it: the bottom left corner */}
            <div className="landing-theme-corner">
              <ThemeSwitch theme={theme} onChange={changeTheme} />
            </div>
          </div>

          <section id="how-it-works" className="landing-section landing-act" aria-labelledby="act-how">
            <h2 id="act-how" className="sr-only">
              How it works
            </h2>
            <Tour mode={mode} />
          </section>
        </div>

        <Privacy onExplore={explore} openRef={openSelfHost} />

        <section id="features" className="landing-section landing-features" aria-labelledby="features-title">
          <h2 id="features-title">Everything you need to manage your career.</h2>

          <ul className="bento" onPointerMove={lightTile}>
            <li className="bento-tile lg">
              <LockKeyhole className="bento-disc" size={22} aria-hidden="true" />
              <h3>
                Your data <mark>stays yours</mark>.
              </h3>
              <p>Your search and your whole career record live in one place, and Pica is built so they stay private.</p>
              <ul className="bento-checks">
                {PROMISES.map((line) => (
                  <li key={line}>
                    <Check size={16} aria-hidden="true" />
                    {line}
                  </li>
                ))}
              </ul>
            </li>

            <Tile
              size="md"
              icon={Mail}
              title="Gmail, if you want it"
              picture={
                <>
                  <span className="vg-mail">
                    <strong>Lumen Labs</strong> Unfortunately, we’ve decided…
                  </span>
                  <span className="vg-tag coral">Rejected</span>
                </>
              }
            >
              Rejection emails mark the application for you, through a script in your own Google account.
            </Tile>

            <Tile
              size="md"
              icon={Coins}
              title="AI costs in plain sight"
              picture={
                <span className="vg-cost">
                  <span>
                    <strong>$1.84</strong> of $5.00 this month
                  </span>
                  <span className="vg-meter">
                    <i style={{ width: '37%' }} />
                  </span>
                </span>
              }
            >
              Every AI call goes through OpenRouter and is logged with what it cost, under a monthly limit you set.
            </Tile>

            <Tile
              size="md"
              icon={Tags}
              title="Companies you remember"
              picture={
                <>
                  <span className="vg-tag sun">Favourite</span>
                  <span className="vg-tag teal">Interested</span>
                  <span className="vg-tag orchid">Ghosted</span>
                  <span className="vg-tag coral">Avoid</span>
                </>
              }
            >
              Tag companies and keep notes on them, so you never apply blind twice.
            </Tile>

            <Tile
              size="md"
              icon={Scale}
              title="Offers side by side"
              picture={
                <span className="vg-offers">
                  <span>
                    <strong>Northwind</strong> €5,200 / mo <span className="vg-tag sun">8 / 10</span>
                  </span>
                  <span>
                    <strong>Brightline</strong> €5,600 / mo <span className="vg-tag teal">6 / 10</span>
                  </span>
                </span>
              }
            >
              Pay on one monthly scale, the stack, and a 1 to 10 score for each as a career move.
            </Tile>

            <Tile size="sm" icon={Link2} title="Add any job by link">
              Paste a listing’s link from any site and Pica reads it in.
            </Tile>

            <Tile size="sm" icon={Rss} title="Only the roles you want">
              Pick role categories, each rated by how well it fits your history. Only those are pulled in.
            </Tile>

            <Tile size="sm" icon={FileJson} title="Take it with you">
              Export your work history to a plain JSON file whenever you like.
            </Tile>

            <Tile size="sm" icon={Code} title="Open source, or at home">
              Every line is public under the AGPL-3.0. Run it on your own hardware:{' '}
              <a
                href="#privacy"
                onClick={(e) => {
                  if (!openSelfHost.current) return
                  e.preventDefault()
                  openSelfHost.current()
                }}
              >
                here’s how
              </a>
              .
            </Tile>

            {explored && (
              <>
                <Tile size="sm" icon={Cpu} title="Your own AI models" selfHosted>
                  Pick the model for each AI task in one file, or point Pica at any OpenAI-compatible endpoint, one on
                  your own machine included.
                </Tile>

                <Tile size="sm" icon={Feather} title="Light as a feather" selfHosted>
                  A Raspberry Pi 2 runs it comfortably, with images for amd64, arm64 and armv7.
                </Tile>

                <Tile size="sm" icon={Code} title="Open source, every line" selfHosted>
                  Read it, change it and build your own under the AGPL-3.0. Nothing is held back.
                </Tile>

                <Tile size="sm" icon={HardDrive} title="Your disk, your rules" selfHosted>
                  Your record is one database file on your own disk: back it up, move it, keep it off the internet.
                </Tile>
              </>
            )}
          </ul>
        </section>
      </main>

      <footer className="landing-foot">
        <div ref={night} className={`landing-night${ready ? ' ready' : ''}`}>
          <Scenes mode={mode} ready={ready}>
            {(m) => (
              <>
                <img className="landing-layer forest" {...layer(SCENES[m].forest)} alt="" loading="lazy" />
                <img className="landing-layer foliage" {...layer(SCENES[m].foliage)} alt="" loading="lazy" />
                <div className="landing-nightfall" />
              </>
            )}
          </Scenes>
          <section className="landing-closing" aria-labelledby="closing-title">
            <Logo className="landing-logo landing-closing-mark" />
            <h2 id="closing-title">
              Get your search <mark>organised</mark>.
            </h2>
            <p>Start with the CV you already have.</p>
            <div className="landing-cta">
              <AccountActions signedIn={signedIn} />
            </div>
            <p className="landing-closing-links">
              <OutLink href={GITHUB_URL}>
                <GithubMark />
                GitHub
              </OutLink>
              <OutLink href={DISCORD_URL}>
                <DiscordMark />
                Join the community
              </OutLink>
            </p>
          </section>
        </div>

        <div className="landing-foot-base">
          <div className="landing-foot-brand">
            <p className="landing-brand">
              <Logo />
              <span>Pica</span>
            </p>
            <p>Your job search organised. Fully Yours.</p>
          </div>
          <nav className="landing-foot-links" aria-label="Footer">
            <div>
              <h3>Pica</h3>
              <ul>
                <li>
                  <a href="#how-it-works">How it works</a>
                </li>
                <li>
                  <a href="#privacy">Privacy</a>
                </li>
                <li>
                  <a href="#features">Features</a>
                </li>
              </ul>
            </div>
            <div>
              <h3>Community</h3>
              <ul>
                <li>
                  <OutLink href={GITHUB_URL}>GitHub</OutLink>
                </li>
                <li>
                  <OutLink href={DISCORD_URL}>Discord</OutLink>
                </li>
              </ul>
            </div>
            <div>
              <h3>Account</h3>
              <ul>
                {signedIn ? (
                  <li>
                    <PathLink to={APP}>Open Pica</PathLink>
                  </li>
                ) : (
                  <>
                    <li>
                      <PathLink to={SIGNUP}>Create account</PathLink>
                    </li>
                    <li>
                      <PathLink to={LOGIN}>Sign in</PathLink>
                    </li>
                  </>
                )}
              </ul>
            </div>
          </nav>
          <p className="landing-foot-legal">
            Pica’s code is open source under the <OutLink href={`${GITHUB_URL}/blob/main/LICENSE`}>AGPL-3.0 licence</OutLink>.
            The Pica name and magpie are reserved: see the <OutLink href={`${GITHUB_URL}/blob/main/BRAND.md`}>brand terms</OutLink>.
          </p>
        </div>
      </footer>
    </div>
  )
}
