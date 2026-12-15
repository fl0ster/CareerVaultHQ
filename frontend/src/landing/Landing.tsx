import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react'
import {
  Bird,
  ChevronDown,
  Coins,
  Code,
  FileJson,
  FileText,
  House,
  LayoutDashboard,
  Link2,
  ListChecks,
  LockKeyhole,
  Mail,
  Plug,
  Rss,
  Scale,
  ShieldCheck,
  Tags,
  TrendingUp,
} from 'lucide-react'
import logo from '../assets/brand/logo.png'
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
import { DISCORD_URL, GITHUB_URL } from './links.ts'
import { OutLink } from './OutLink.tsx'
import { SelfHost } from './SelfHost.tsx'
import { Tour } from './Tour.tsx'
import './landing.css'

const LAYERS = [sky1280, forest1280, magpie720, foliage1280]

/** How far a scene has scrolled out of view at the top: 0 while whole, 1 once gone. */
const leaving = (box: DOMRect) => -box.top / box.height
/** How far a scene has come into view from the bottom: 0 while below the fold, 1 once whole. */
const arriving = (box: DOMRect) => (window.innerHeight - box.top) / box.height
/** How far the page has scrolled through a section taller than the screen: 0 at its top, 1 at its end. */
const through = (box: DOMRect) => -box.top / Math.max(1, box.height - window.innerHeight)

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

/** True once every layer has decoded, so the scene fades in whole instead of layer by layer. */
function useLayersReady() {
  const [ready, setReady] = useState(false)
  useEffect(() => {
    let live = true
    Promise.allSettled(
      LAYERS.map((src) => {
        const img = new Image()
        img.src = src
        return img.decode()
      }),
    ).then(() => live && setReady(true))
    return () => {
      live = false
    }
  }, [])
  return ready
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

/** The Sunset tokens on the whole document while the page shows: it is dark only. */
function useSunset() {
  useEffect(() => {
    const root = document.documentElement
    root.classList.add('sunset')
    return () => root.classList.remove('sunset')
  }, [])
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
function AccountActions({ signedIn }: { signedIn: boolean }) {
  if (signedIn) {
    return (
      <PathLink to={APP} className="button primary">
        Open Pica
      </PathLink>
    )
  }
  return [
    <PathLink key="create" to={SIGNUP} className="button primary">
      Create account
    </PathLink>,
    <PathLink key="sign-in" to={LOGIN} className="button secondary">
      Sign in
    </PathLink>,
  ]
}

/** A heading that opens one part of the page, drawn out to the edge by a hairline. */
function ActHead({ id, title, children }: { id: string; title: ReactNode; children: ReactNode }) {
  return (
    <header className="landing-act-head">
      <h2 id={id}>{title}</h2>
      <p>{children}</p>
    </header>
  )
}

type Point = { icon: typeof Tags; title: string; text: ReactNode }

/** The smaller features, one line each, under the three with pictures. */
const GLANCE: Point[] = [
  { icon: Link2, title: 'Add any job by link', text: 'Paste a listing’s link from any site and Pica reads it in.' },
  {
    icon: Rss,
    title: 'Only the roles you want',
    text: 'Pick role categories, each rated by how well it fits your history. Only those are pulled in.',
  },
  { icon: ListChecks, title: 'Every interview round', text: 'Each round on a stepper, and the next one on your dashboard.' },
  { icon: Scale, title: 'Offers side by side', text: 'Pay on one monthly scale, with the stack and the growth, compared.' },
  {
    icon: TrendingUp,
    title: 'Is it a step up?',
    text: 'Each offer is scored 1 to 10 as a career move, with a short recommendation.',
  },
  {
    icon: LayoutDashboard,
    title: 'Your search on one page',
    text: 'Where your applications went, new jobs per day and the interviews coming up.',
  },
  { icon: FileText, title: 'PDFs ready to send', text: 'Every tailored CV is typeset in LaTeX into a clean PDF.' },
  {
    icon: Bird,
    title: 'Work you can see',
    text: 'The magpie shows what runs in the background: scoring, tailoring, checking mail.',
  },
  {
    icon: Plug,
    title: 'Your own job boards',
    text: 'Self-hosting? Drop a source module into a folder and one more board is scraped.',
  },
]

/** What Pica promises about the record it keeps. */
const PROMISES: Point[] = [
  {
    icon: LockKeyhole,
    title: 'Yours alone',
    text: 'Every account is walled off in the database itself, not just in the app. Nobody browses your record.',
  },
  {
    icon: ShieldCheck,
    title: 'No ads, no trackers',
    text: 'The page and the app carry no analytics or ad scripts. Your record is never sold or shared.',
  },
  {
    icon: Rss,
    title: 'The job feed knows nothing about you',
    text: 'Only public listings come in from it, and nothing about you is ever sent to it.',
  },
  {
    icon: Mail,
    title: 'Gmail on your terms',
    text: 'Off until you connect it, through a script in your own Google account that you can remove any time.',
  },
  {
    icon: Coins,
    title: 'AI you can see',
    text: 'The AI parts send your text to the model through OpenRouter, and every call is logged with what it cost.',
  },
  {
    icon: FileJson,
    title: 'Take it with you',
    text: 'Export your work history to a plain JSON file whenever you like, and import it anywhere Pica runs.',
  },
  {
    icon: Code,
    title: 'Open source',
    text: 'Every line is public under the GPL-3.0, so anyone can check what Pica does with your data.',
  },
  {
    icon: House,
    title: 'Or keep it at home',
    text: (
      <>
        Run Pica on your own hardware, down to a Raspberry Pi. <a href="#self-host">Here’s how.</a>
      </>
    ),
  },
]

/**
 * The public page of the managed service: what Pica is, for people deciding whether to use it.
 * Makes no calls of its own. Signed in (on /about) it offers the way back into the app instead
 * of sign-in. Dark only: a painted golden-hour hero, the Sunset ground, and the same forest
 * again at nightfall under the footer.
 */
export default function Landing({ signedIn }: { signedIn: boolean }) {
  useSunset()
  const hero = useRef<HTMLDivElement>(null)
  const night = useRef<HTMLDivElement>(null)
  const features = useRef<HTMLElement>(null)
  useScrollProgress(hero, leaving)
  useScrollProgress(features, through)
  useScrollProgress(night, arriving)
  const ready = useLayersReady()
  const scrolled = useScrolled()

  return (
    <div className="landing">
      <header className={`landing-bar${scrolled ? ' scrolled' : ''}`}>
        <div className="landing-bar-inner">
          <a href="#" className="landing-brand" aria-label="Pica, back to the top">
            <img src={logo} alt="" />
            <span>Pica</span>
          </a>
          <nav className="landing-bar-sections" aria-label="On this page">
            <a href="#features">Features</a>
            <a href="#self-host">Self-host</a>
            <a href="#data">Privacy</a>
            <OutLink href={GITHUB_URL}>Resources</OutLink>
          </nav>
          <div className="landing-bar-account">
            {signedIn ? (
              <PathLink to={APP} className="button primary">
                Open Pica
              </PathLink>
            ) : (
              <>
                <PathLink to={LOGIN} className="button secondary">
                  Sign in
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
        <div ref={hero} className={`landing-hero${ready ? ' ready' : ''}`}>
          <img
            className="landing-layer sky"
            src={sky1280}
            srcSet={`${sky1280} 1280w, ${sky2560} 2560w`}
            sizes="100vw"
            alt=""
            fetchPriority="high"
          />
          <img
            className="landing-layer forest"
            src={forest1280}
            srcSet={`${forest1280} 1280w, ${forest2560} 2560w`}
            sizes="100vw"
            alt=""
            aria-hidden="true"
          />
          <img
            className="landing-layer foliage"
            src={foliage1280}
            srcSet={`${foliage1280} 1280w, ${foliage2560} 2560w`}
            sizes="100vw"
            alt=""
            aria-hidden="true"
          />
          <div className="landing-dusk" aria-hidden="true" />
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
              Organize. Track. <mark>Land.</mark>
            </h1>
            <p className="landing-lede">
              A private home for your career. It scores every listing against your goals, tailors a CV to each role from your real history, and tracks every application to an offer.
            </p>
            <div className="landing-cta">
              <AccountActions signedIn={signedIn} />
            </div>
          </section>
          <a href="#features" className="landing-scroll-hint">
            Scroll to see it work
            <ChevronDown size={18} aria-hidden="true" />
          </a>
        </div>

        <section ref={features} id="features" className="landing-section landing-act" aria-labelledby="act-features">
          <div className="landing-act-scene" aria-hidden="true">
            <div>
              <img
                className="landing-layer sky"
                src={sky1280}
                srcSet={`${sky1280} 1280w, ${sky2560} 2560w`}
                sizes="100vw"
                alt=""
              />
              <img
                className="landing-layer forest"
                src={forest1280}
                srcSet={`${forest1280} 1280w, ${forest2560} 2560w`}
                sizes="100vw"
                alt=""
              />
            </div>
          </div>
          <h2 id="act-features" className="sr-only">
            See it work
          </h2>
          <Tour />
        </section>

        <SelfHost />

        <section id="details" className="landing-section" aria-labelledby="act-details">
          <ActHead id="act-details" title="The details">
            The smaller things worth knowing about, at a glance.
          </ActHead>

          <ul className="landing-details">
            <li>
              <div className="detail-picture" aria-hidden="true">
                <span className="vg-tag sun">Favourite</span>
                <span className="vg-tag teal">Interested</span>
                <span className="vg-tag orchid">Ghosted</span>
                <span className="vg-tag coral">Avoid</span>
              </div>
              <h3>
                <Tags size={17} aria-hidden="true" /> Companies you remember
              </h3>
              <p>Tag companies and keep notes on them, so you never apply blind twice.</p>
            </li>
            <li>
              <div className="detail-picture" aria-hidden="true">
                <span className="vg-mail">
                  <strong>Lumen Labs</strong> Unfortunately, we’ve decided…
                </span>
                <span className="vg-tag coral">Rejected</span>
              </div>
              <h3>
                <Mail size={17} aria-hidden="true" /> Gmail, if you want it
              </h3>
              <p>Rejection emails mark the application for you, and interview steps get picked up.</p>
            </li>
            <li>
              <div className="detail-picture" aria-hidden="true">
                <span className="vg-cost">
                  <span>
                    <strong>$1.84</strong> of $5.00 this month
                  </span>
                  <span className="vg-meter">
                    <i style={{ width: '37%' }} />
                  </span>
                </span>
              </div>
              <h3>
                <Coins size={17} aria-hidden="true" /> AI costs in plain sight
              </h3>
              <p>Every AI call is logged with what it cost, under a monthly limit you set.</p>
            </li>
          </ul>

          <ul className="landing-glance">
            {GLANCE.map(({ icon: Icon, title, text }) => (
              <li key={title}>
                <Icon size={20} aria-hidden="true" />
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section id="data" className="landing-section landing-data" aria-labelledby="data-title">
          <div className="landing-data-head">
            <p className="landing-kicker">Privacy</p>
            <h2 id="data-title">
              Your data <mark>stays yours</mark>.
            </h2>
            <p>
              A record of your whole working life is worth keeping safe. Pica is built around one rule: it works for
              you, and nobody else.
            </p>
          </div>
          <ul className="landing-promises">
            {PROMISES.map(({ icon: Icon, title, text }) => (
              <li key={title}>
                <Icon size={22} aria-hidden="true" />
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="landing-foot">
        <div ref={night} className={`landing-night${ready ? ' ready' : ''}`}>
          <img
            className="landing-layer forest"
            src={forest1280}
            srcSet={`${forest1280} 1280w, ${forest2560} 2560w`}
            sizes="100vw"
            alt=""
            loading="lazy"
          />
          <img
            className="landing-layer foliage"
            src={foliage1280}
            srcSet={`${foliage1280} 1280w, ${foliage2560} 2560w`}
            sizes="100vw"
            alt=""
            loading="lazy"
          />
          <div className="landing-nightfall" aria-hidden="true" />
          <section className="landing-closing" aria-labelledby="closing-title">
            <img className="landing-closing-mark" src={logo} alt="" />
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
              <img src={logo} alt="" />
              <span>Pica</span>
            </p>
            <p>Your job search organised. Fully Yours.</p>
          </div>
          <nav className="landing-foot-links" aria-label="Footer">
            <div>
              <h3>Pica</h3>
              <ul>
                <li>
                  <a href="#features">What it does</a>
                </li>
                <li>
                  <a href="#data">Your data</a>
                </li>
                <li>
                  <a href="#self-host">Host it yourself</a>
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
            Pica is open source under the <OutLink href={`${GITHUB_URL}/blob/main/LICENSE`}>GPL-3.0 licence</OutLink>.
          </p>
        </div>
      </footer>
    </div>
  )
}
