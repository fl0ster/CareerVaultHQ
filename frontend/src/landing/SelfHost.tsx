import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Check, Copy, KeyRound, Server } from 'lucide-react'
import { SIGNUP } from '../auth/path.ts'
import { PathLink } from '../auth/PathLink.tsx'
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

/**
 * Self-hosting, set apart from the rest of the page on the app's ink ground: offered as the
 * alternative to the managed version, with what it takes and the exact commands for the
 * visitor's system, each step ready to copy.
 */
export function SelfHost() {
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
    <section id="install" className="landing-selfhost" aria-labelledby="selfhost-title">
      <MatrixRain />
      <div className="landing-selfhost-inner">
        <header className="landing-selfhost-head">
          <p className="landing-kicker">Install</p>
          <h2 id="selfhost-title">
            Or run it <mark>yourself</mark>.
          </h2>
          <p>
            The easy way to use Pica is the managed version: <PathLink to={SIGNUP}>create an account</PathLink> and
            start, with nothing to install. If you would rather keep your record on your own hardware, Pica is open
            source, and you can host it on a server or run it on your own computer. And it is light: a
            Raspberry Pi 2 runs it comfortably.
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
    </section>
  )
}
