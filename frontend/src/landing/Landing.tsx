import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, Coins, FileUp, Mail, Tags } from 'lucide-react'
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
import SwipeDemo from './SwipeDemo.tsx'
import './landing.css'

export const GITHUB_URL = 'https://github.com/fl0ster/CareerVaultHQ'
// TODO: the real invite link once the server is up.
export const DISCORD_URL = 'https://discord.gg/REPLACE_ME'

const LAYERS = [sky1280, forest1280, magpie720, foliage1280]

/**
 * How far the hero has scrolled out of view, 0 to 1, as `--p` on `ref`: the layers move at
 * their own speeds against the page. Runs only while the hero is on screen, and not at all with
 * reduced motion.
 */
function useScrollProgress(ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = ref.current
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    let visible = true
    const update = () => {
      frame = 0
      const p = Math.min(1, Math.max(0, -el.getBoundingClientRect().top / el.offsetHeight))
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
  }, [ref])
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

/**
 * The account actions: a way back into the app when signed in, otherwise sign-up and sign-in
 * (or sign-up alone, with `createOnly`).
 */
function AccountActions({ signedIn, createOnly }: { signedIn: boolean; createOnly?: boolean }) {
  if (signedIn) {
    return (
      <PathLink to={APP} className="button primary">
        Open Pica
      </PathLink>
    )
  }
  const create = (
    <PathLink key="create" to={SIGNUP} className="button primary">
      Create account
    </PathLink>
  )
  if (createOnly) return create
  return [
    create,
    <PathLink key="sign-in" to={LOGIN} className="button secondary">
      Sign in
    </PathLink>,
  ]
}

function OutLink({ href, children, className }: { href: string; children: ReactNode; className?: string }) {
  return (
    <a href={href} className={className} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  )
}

/* ---------------- Pictures of the app, made of its own parts (illustrative data) ---------------- */

function CareerPicture() {
  return (
    <div className="vg vg-career">
      <ul className="vg-history">
        <li className="teal">
          <strong>Senior developer</strong>
          <span>Fjord Systems</span>
          <time>2022 – now</time>
        </li>
        <li className="orchid">
          <strong>Developer</strong>
          <span>Lumen Labs</span>
          <time>2019 – 2022</time>
        </li>
        <li className="coral">
          <strong>Cloud architect</strong>
          <span>Certificate</span>
          <time>2021</time>
        </li>
      </ul>
      <div className="vg-journal">
        <p>March, summed up</p>
        <ul>
          <li>Led the move to event-driven billing</li>
          <li>Cut CI time from 18 to 6 minutes</li>
          <li>Mentored two new developers</li>
        </ul>
      </div>
    </div>
  )
}

const RECORD = [
  { text: 'Event-driven billing', pick: true },
  { text: 'Design system in React', pick: false },
  { text: 'CI from 18 to 6 minutes', pick: true },
  { text: 'On-call rota lead', pick: false },
  { text: 'PostgreSQL partitioning', pick: true },
  { text: 'Mentored two developers', pick: false },
]

function CvPicture() {
  return (
    <div className="vg vg-cv">
      <div className="vg-record">
        <p>Your record</p>
        <ul>
          {RECORD.map(({ text, pick }) => (
            <li key={text} className={pick ? 'pick' : undefined}>
              {text}
            </li>
          ))}
        </ul>
      </div>
      <ArrowRight className="vg-arrow" size={22} />
      <div className="vg-paper">
        <span className="vg-paper-tag">PDF</span>
        <strong>Alex Kowalski</strong>
        <small>Backend engineer</small>
        <i className="rule" />
        <ul>
          {RECORD.filter((r) => r.pick).map(({ text }) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
        <i className="line" />
        <i className="line short" />
        <i className="line" />
      </div>
    </div>
  )
}

const STEPS: { label: string; state: 'done' | 'now' | 'next' }[] = [
  { label: 'Applied', state: 'done' },
  { label: 'Screen', state: 'done' },
  { label: 'Technical', state: 'done' },
  { label: 'Final', state: 'now' },
  { label: 'Offer', state: 'next' },
]

function PipelinePicture() {
  return (
    <div className="vg vg-pipeline">
      <ol className="vg-stepper">
        {STEPS.map(({ label, state }) => (
          <li key={label} className={state}>
            <i>{state === 'done' && <Check size={13} strokeWidth={3} />}</i>
            {label}
          </li>
        ))}
      </ol>
      <div className="vg-offers">
        <div>
          <small>Northwind</small>
          <strong>€6,400</strong>
          <span>a month, remote</span>
          <em>Higher pay</em>
        </div>
        <div>
          <small>Fjord Systems</small>
          <strong>€5,900</strong>
          <span>a month, hybrid</span>
          <em className="teal">Lead role</em>
        </div>
      </div>
    </div>
  )
}

/** A big feature: a sentence that sells it, a line that explains it, and its picture. */
function Feature({ title, children, picture }: { title: ReactNode; children: ReactNode; picture: ReactNode }) {
  return (
    <article className="landing-feature">
      <div className="landing-feature-copy">
        <h3>{title}</h3>
        <p>{children}</p>
      </div>
      <div className="landing-feature-picture" aria-hidden="true">
        {picture}
      </div>
    </article>
  )
}

/**
 * The public page of the managed service: what Pica is, for people deciding whether to use it.
 * Makes no calls of its own. Signed in (on /about) it offers the way back into the app instead
 * of sign-in. Dark only: a painted golden-hour hero, then the Sunset ground.
 */
export default function Landing({ signedIn }: { signedIn: boolean }) {
  useSunset()
  const hero = useRef<HTMLDivElement>(null)
  useScrollProgress(hero)
  const ready = useLayersReady()

  return (
    <div className="landing">
      <header className="landing-bar">
        <p className="landing-brand">
          <img src={logo} alt="" />
          <span>Pica</span>
        </p>
        <nav aria-label="Pica elsewhere and your account">
          <OutLink href={GITHUB_URL} className="landing-icon-link">
            <GithubMark />
            <span className="sr-only">Pica on GitHub</span>
          </OutLink>
          <OutLink href={DISCORD_URL} className="button landing-discord">
            <DiscordMark />
            Join community
          </OutLink>
          <PathLink to={signedIn ? APP : LOGIN} className="button secondary landing-bar-account">
            {signedIn ? 'Open Pica' : 'Sign in'}
          </PathLink>
        </nav>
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
            <h1 id="landing-title">
              A home for your <mark>whole career</mark>, not just the job hunt.
            </h1>
            <p className="landing-lede">
              Write down your work as it happens. When you start looking, Pica finds jobs that fit, builds{' '}
              <mark>a CV for each one</mark> from your record, and follows every application to an offer.
            </p>
            <div className="landing-cta">
              <AccountActions signedIn={signedIn} />
            </div>
          </section>
        </div>

        <section className="landing-section landing-features" aria-label="What Pica does">
          <Feature
            title={
              <>
                Your whole career, written down <mark>as it happens</mark>.
              </>
            }
            picture={<CareerPicture />}
          >
            Positions, education and certificates on one timeline. While you’re in a job, jot down what you did, and
            Pica sums up each month so nothing slips away before you need it.
          </Feature>
          <Feature
            title={
              <>
                Jobs come to you, <mark>already scored</mark>.
              </>
            }
            picture={<SwipeDemo />}
          >
            Pica gathers listings from job boards and scores each one against your record, with the reasons. Swipe
            through them: keep what’s worth a look, pass on the rest.
          </Feature>
          <Feature
            title={
              <>
                A CV written <mark>for this job</mark>, from your real record.
              </>
            }
            picture={<CvPicture />}
          >
            Pica picks the achievements that fit the listing and builds a clean PDF. It only uses what you’ve written
            down, so nothing is made up.
          </Feature>
          <Feature
            title={
              <>
                Every application, <mark>followed to an offer</mark>.
              </>
            }
            picture={<PipelinePicture />}
          >
            Track each application through its interview rounds, then compare offers side by side when they come in.
          </Feature>

          <ul className="landing-extras" aria-label="And also">
            <li>
              <div className="extra-picture" aria-hidden="true">
                <span className="vg-file">
                  <FileUp size={15} /> my-cv.pdf
                </span>
                <ArrowRight size={15} />
                <span className="vg-tag teal">3 positions found</span>
              </div>
              <h4>
                <FileUp size={16} aria-hidden="true" /> Start from your CV
              </h4>
              <p>Upload the one you have and Pica fills in your history.</p>
            </li>
            <li>
              <div className="extra-picture" aria-hidden="true">
                <span className="vg-tag sun">Favourite</span>
                <span className="vg-tag teal">Interested</span>
                <span className="vg-tag orchid">Ghosted</span>
                <span className="vg-tag coral">Avoid</span>
              </div>
              <h4>
                <Tags size={16} aria-hidden="true" /> Companies you remember
              </h4>
              <p>Tag companies and keep notes on them, so you never apply blind twice.</p>
            </li>
            <li>
              <div className="extra-picture" aria-hidden="true">
                <span className="vg-mail">
                  <strong>Lumen Labs</strong> Unfortunately, we’ve decided…
                </span>
                <span className="vg-tag coral">Rejected</span>
              </div>
              <h4>
                <Mail size={16} aria-hidden="true" /> Gmail, if you want it
              </h4>
              <p>Rejection emails mark the application for you, and interview steps get picked up.</p>
            </li>
            <li>
              <div className="extra-picture" aria-hidden="true">
                <span className="vg-cost">
                  <span>
                    <strong>$1.84</strong> of $5.00 this month
                  </span>
                  <span className="vg-meter">
                    <i style={{ width: '37%' }} />
                  </span>
                </span>
              </div>
              <h4>
                <Coins size={16} aria-hidden="true" /> AI costs in plain sight
              </h4>
              <p>Every AI call is logged with what it cost, under a monthly limit you set.</p>
            </li>
          </ul>
        </section>

        <section className="landing-section landing-data" aria-labelledby="data-title">
          <h2 id="data-title">
            Your data <mark>stays yours</mark>.
          </h2>
          <p>
            Pica is private by design: your record is yours alone, and you can export all of it whenever you like.
          </p>
          <p className="landing-self-host">
            Prefer your own computer?{' '}
            <OutLink href={`${GITHUB_URL}#run-it-raspberry-pi--docker-compose`}>
              Here’s how to host Pica yourself.
            </OutLink>
          </p>
        </section>

        <section className="landing-section landing-closing" aria-labelledby="closing-title">
          <h2 id="closing-title">
            Start your record <mark>today</mark>.
          </h2>
          <p>It’ll be ready the next time you need a CV.</p>
          <div className="landing-cta">
            <AccountActions signedIn={signedIn} createOnly />
            <OutLink href={DISCORD_URL} className="button secondary">
              <DiscordMark />
              Join the community
            </OutLink>
          </div>
        </section>
      </main>

      <footer className="landing-foot">
        <p>Pica is open source under the GPL-3.0 licence.</p>
        <nav aria-label="Footer">
          <OutLink href={GITHUB_URL}>GitHub</OutLink>
          <OutLink href={DISCORD_URL}>Discord</OutLink>
          {signedIn ? <PathLink to={APP}>Open Pica</PathLink> : <PathLink to={LOGIN}>Sign in</PathLink>}
        </nav>
      </footer>
    </div>
  )
}
