import {
  type AnimationEvent,
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Check,
  Copy,
  EyeOff,
  FolderOpen,
  KeyRound,
  LockKeyhole,
  Send,
  Server,
  ShieldCheck,
  Terminal,
  Trash2,
} from 'lucide-react'
import { RAW_URL, SELF_HOST_GUIDE_URL } from './links.ts'
import { MatrixRain } from './MatrixRain.tsx'
import { OutLink } from './OutLink.tsx'

type System = 'linux' | 'mac' | 'windows'

/** One step of an install: what it does, the commands to paste, and what to know about them. */
type Step = { title: string; code: string; note?: ReactNode }

const LOCAL = <code>http://localhost:8000</code>

/** The first visit makes the account, so the steps end by saying to make it straight away. */
const startNote = (where: ReactNode) => (
  <>
    Then open {where} and create your account straight away: the first visitor gets to make it. The first start takes
    a few minutes while the images download.
  </>
)

const download = (curl: string) =>
  [
    `${curl} -fsSL -o docker-compose.yml ${RAW_URL}/docker-compose.yml`,
    `${curl} -fsSL -o .env ${RAW_URL}/.env.example`,
  ].join('\n')

/** The install for each system: three steps, each its own block to copy, since the middle one is an editor. */
const SYSTEMS: Record<System, { label: string; prompt: string; steps: Step[] }> = {
  linux: {
    label: 'Linux & Pi',
    prompt: '$',
    steps: [
      { title: 'Download Pica', code: `mkdir pica && cd pica\n${download('curl')}` },
      {
        title: 'Add your OpenRouter key',
        code: 'nano .env',
        note: (
          <>
            Paste the key after <code>OPENROUTER_API_KEY=</code>, save with Ctrl+O and close with Ctrl+X.
          </>
        ),
      },
      {
        title: 'Start it',
        code: 'docker compose up -d',
        note: startNote(
          <>
            {LOCAL}, or <code>http://&lt;pi-address&gt;:8000</code> from another computer,
          </>,
        ),
      },
    ],
  },
  mac: {
    label: 'macOS',
    prompt: '%',
    steps: [
      { title: 'Download Pica', code: `mkdir pica && cd pica\n${download('curl')}` },
      {
        title: 'Add your OpenRouter key',
        code: 'open -e .env',
        note: (
          <>
            Paste the key after <code>OPENROUTER_API_KEY=</code> and save.
          </>
        ),
      },
      { title: 'Start it', code: 'docker compose up -d', note: startNote(<>{LOCAL}</>) },
    ],
  },
  windows: {
    label: 'Windows',
    prompt: 'PS>',
    steps: [
      {
        title: 'Download Pica',
        code: `mkdir pica; cd pica\n${download('curl.exe')}`,
        note: 'In PowerShell. Type curl.exe in full: plain curl means something else there.',
      },
      {
        title: 'Add your OpenRouter key',
        code: 'notepad .env',
        note: (
          <>
            Paste the key after <code>OPENROUTER_API_KEY=</code> and save.
          </>
        ),
      },
      { title: 'Start it', code: 'docker compose up -d', note: startNote(<>{LOCAL}</>) },
    ],
  },
}

const ORDER: System[] = ['linux', 'mac', 'windows']

/** The visitor's own system, to open on its tab; Linux for anything else. */
function guessSystem(): System {
  const ua = navigator.userAgent
  if (/Windows/i.test(ua)) return 'windows'
  if (/Macintosh|Mac OS X/i.test(ua) && !/iPhone|iPad/i.test(ua)) return 'mac'
  return 'linux'
}

/** Commands to paste, each line behind the shell's prompt (drawn, not copied), and a copy button. */
function Commands({ code, prompt }: { code: string; prompt: string }) {
  const [copied, setCopied] = useState(false)
  const timer = useRef(0)
  useEffect(() => () => window.clearTimeout(timer.current), [])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code)
    } catch {
      return
    }
    setCopied(true)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div className="landing-shell">
      <pre style={{ '--prompt': `'${prompt} '` } as CSSProperties}>
        <code>
          {code.split('\n').map((line, i) => (
            <span key={i}>{line}</span>
          ))}
        </code>
      </pre>
      <button type="button" className="landing-copy" onClick={() => void copy()} aria-label={copied ? 'Copied' : 'Copy the commands'}>
        {copied ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}
        <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
      </button>
    </div>
  )
}

/** The two faces of the section: how the managed version keeps a record private, and hosting it yourself. */
type View = 'privacy' | 'selfhost'

/** Which way a switch goes: in, from privacy to self-hosting, or back out. */
type Direction = 'in' | 'out'

/** The longest the band's height eases to a new view's, in ms (`.landing-privacy`'s transition, with room). */
const RESIZE_MS = 600

/** What Pica promises about a record: the four cards of the privacy view. */
const PROMISES = [
  {
    icon: Send,
    title: 'Nothing is sent without your yes.',
    body: 'Pica never applies for a job or emails anyone for you. Every application and every message goes out from you, when you decide.',
  },
  {
    icon: BadgeCheck,
    title: 'It never adds a fact you didn’t give it.',
    body: 'Each CV is written from your own history. Pica picks, trims and rephrases what you told it, and never invents a skill, a title or a number.',
  },
  {
    icon: Trash2,
    title: 'Delete everything in one step.',
    body: 'Close your account and every job, application, note and CV goes with it, for good.',
  },
  {
    icon: FolderOpen,
    title: 'Your data is plain files you own.',
    body: 'Take your whole record with you whenever you like, in plain files any other tool can read.',
  },
]

/** How the managed version keeps a record apart and out of sight, one line each. */
const SAFEGUARDS = [
  {
    icon: ShieldCheck,
    title: 'Walled off in the database itself.',
    body: 'Row-level security keeps every account apart, even if a query forgot to filter.',
  },
  { icon: LockKeyhole, title: 'Encrypted on the way.', body: 'Pica is only ever served over HTTPS.' },
  { icon: EyeOff, title: 'No ads, no trackers.', body: 'Your record is never sold or shared.' },
]

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** How the managed version keeps a record private and what Pica promises about it, with the way through to hosting it yourself. */
function PrivacyView({ onHost }: { onHost: () => void }) {
  return (
    <div className="landing-selfhost-inner">
      <header className="landing-selfhost-head">
        <p className="landing-kicker">Privacy</p>
        <h2 id="privacy-title">
          Private <mark>by design</mark>.
        </h2>
        <p>
          Your career record is the most personal thing you keep online, so the managed version of Pica treats it that
          way. It is yours alone and serves only your own search: Pica works for you, and never behind your back.
        </p>
        <ul className="landing-needs" aria-label="How your record is kept">
          {SAFEGUARDS.map(({ icon: Icon, title, body }) => (
            <li key={title}>
              <Icon size={18} aria-hidden="true" />
              <span>
                <strong>{title}</strong> {body}
              </span>
            </li>
          ))}
        </ul>
        <button type="button" className="landing-text-button" onClick={onHost}>
          <Terminal size={17} aria-hidden="true" />
          Host Pica Yourself
          <ArrowRight size={17} aria-hidden="true" />
        </button>
      </header>

      <ul className="landing-safeguards" aria-label="What Pica promises">
        {PROMISES.map(({ icon: Icon, title, body }) => (
          <li key={title}>
            <Icon size={20} aria-hidden="true" />
            <span>
              <strong>{title}</strong> {body}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Hosting Pica yourself: what it takes, how light it is, and the commands for the visitor's system. */
function SelfHostView({ onBack }: { onBack: () => void }) {
  const [system, setSystem] = useState<System>(guessSystem)
  const tabs = useRef<Partial<Record<System, HTMLButtonElement | null>>>({})
  const current = SYSTEMS[system]

  const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const next = ORDER[(ORDER.indexOf(system) + step + ORDER.length) % ORDER.length]
    setSystem(next)
    tabs.current[next]?.focus()
  }

  return (
    <div className="landing-selfhost-inner">
      <header className="landing-selfhost-head">
        <p className="landing-kicker">Self-host</p>
        <h2 id="privacy-title">
          Run it <mark>yourself</mark>.
        </h2>
        <p>
          Pica is open source and light enough for nearly anything you own: a Raspberry Pi 2 runs it comfortably. Host
          it on your server or your own computer, and you have full control: your record stays on your own disk, and
          you decide who can reach it, which AI models it uses and when it updates.
        </p>
        <ul className="landing-needs" aria-label="What you need">
          <li>
            <Server size={18} aria-hidden="true" />
            <span>
              <strong>A computer with <OutLink href="https://docs.docker.com/get-started/get-docker/">Docker</OutLink>.</strong>{' '}
              Linux, macOS or Windows; images for amd64, arm64 and armv7.
            </span>
          </li>
          <li>
            <KeyRound size={18} aria-hidden="true" />
            <span>
              <strong>An OpenRouter key</strong> for the AI parts.{' '}
              <OutLink href="https://openrouter.ai/keys">Get one here.</OutLink>
            </span>
          </li>
        </ul>
        <p className="landing-selfhost-more">
          Remote job feeds, your own job boards and the rest:{' '}
          <OutLink href={SELF_HOST_GUIDE_URL}>the full guide on GitHub</OutLink>.
        </p>
        <button type="button" className="landing-text-button back" onClick={onBack}>
          <ArrowLeft size={17} aria-hidden="true" />
          Back to privacy
        </button>
      </header>

      <div className="landing-selfhost-steps">
        <div className="landing-tabs landing-systems" role="tablist" aria-label="Your system" onKeyDown={onTabKey}>
          {ORDER.map((key) => (
            <button
              key={key}
              ref={(b) => {
                tabs.current[key] = b
              }}
              type="button"
              role="tab"
              id={`system-${key}`}
              aria-controls="system-steps"
              aria-selected={key === system}
              tabIndex={key === system ? 0 : -1}
              onClick={() => setSystem(key)}
            >
              {SYSTEMS[key].label}
            </button>
          ))}
        </div>
        <ol id="system-steps" role="tabpanel" aria-labelledby={`system-${system}`} className="landing-install">
          {current.steps.map((step) => (
            <li key={step.title}>
              <h3>{step.title}</h3>
              <Commands code={step.code} prompt={current.prompt} />
              {step.note && <p>{step.note}</p>}
            </li>
          ))}
        </ol>
      </div>
    </div>
  )
}

/**
 * Privacy, set apart from the rest of the page on the app's ink ground: how the managed version
 * keeps a record private, and behind it the way to host Pica yourself, with the exact commands for
 * the visitor's system. The two swap in place with a blur zoom that overlaps them: going in,
 * privacy zooms past the reader while self-hosting comes up from within it; coming back runs in
 * reverse. Meanwhile the band eases to the new view's height. Only self-hosting has the falling
 * characters behind it. `onExplore` is told each time self-hosting opens; `openRef` is given a way
 * for the rest of the page to open it.
 */
export function Privacy({
  onExplore,
  openRef,
}: {
  onExplore: () => void
  openRef: RefObject<(() => void) | null>
}) {
  const [view, setView] = useState<View>('privacy')
  // The view on its way out while the new one comes in, and which way they are going
  const [leaving, setLeaving] = useState<{ view: View; direction: Direction } | null>(null)
  const section = useRef<HTMLElement>(null)
  const settle = useRef(0)
  // Set by a switch, so the new view takes the focus from the button that left with the old one
  const switched = useRef(false)
  useEffect(() => () => window.clearTimeout(settle.current), [])

  const go = (next: View) => {
    if (next === view) return
    if (next === 'selfhost') onExplore()
    switched.current = true
    const el = section.current
    // Coming back from far down the steps: return to the top of the section first
    if (el && el.getBoundingClientRect().top < 0) {
      el.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'start' })
    }
    if (el && !reducedMotion()) {
      // Hold the band at the height it has now (mid-ease if a switch is still running), to ease it
      // to the new view's once that is in
      window.clearTimeout(settle.current)
      el.style.height = `${el.getBoundingClientRect().height}px`
      setLeaving({ view, direction: next === 'selfhost' ? 'in' : 'out' })
    }
    setView(next)
  }

  useEffect(() => {
    openRef.current = () => {
      section.current?.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'start' })
      go('selfhost')
    }
  })

  // The new view is in (the old one, lifted out of the flow, no longer counts): ease the held
  // height to the new one's, then let it go
  useLayoutEffect(() => {
    const el = section.current
    if (!el) return
    if (switched.current) {
      el.querySelector<HTMLElement>('.landing-privacy-view:not(.leaving) .landing-text-button')?.focus({ preventScroll: true })
    }
    if (!el.style.height) return
    const from = el.style.height
    el.style.height = ''
    const to = el.getBoundingClientRect().height
    el.style.height = from
    void el.offsetHeight
    el.style.height = `${to}px`
    settle.current = window.setTimeout(() => {
      el.style.height = ''
    }, RESIZE_MS)
  }, [view])

  const onAnimationEnd = (e: AnimationEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget) setLeaving(null)
  }

  const shown = leaving ? [leaving.view, view] : [view]

  return (
    <section
      ref={section}
      id="privacy"
      className={`landing-selfhost landing-privacy${leaving ? ' moving' : ''}${view === 'selfhost' ? ' raining' : ''}`}
      aria-labelledby="privacy-title"
    >
      <MatrixRain on={view === 'selfhost'} />
      {shown.map((v) => {
        const out = v !== view
        const motion = leaving ? `${out ? 'leaving' : 'entering'} ${leaving.direction}` : ''
        return (
          <div
            key={v}
            className={`landing-privacy-view ${motion}`}
            inert={out}
            onAnimationEnd={out ? undefined : onAnimationEnd}
          >
            {v === 'privacy' ? <PrivacyView onHost={() => go('selfhost')} /> : <SelfHostView onBack={() => go('privacy')} />}
          </div>
        )
      })}
    </section>
  )
}
