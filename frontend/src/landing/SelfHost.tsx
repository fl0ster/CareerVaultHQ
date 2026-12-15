import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Check, Copy, Cpu, KeyRound, Server } from 'lucide-react'
import { RAW_URL, SELF_HOST_GUIDE_URL } from './links.ts'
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

/**
 * The install for each system, step by step. Each step is its own block to copy, because some of
 * them need something done in between (log in again, start Docker Desktop, edit the settings).
 */
const SYSTEMS: Record<System, { label: string; prompt: string; steps: Step[]; update: string }> = {
  linux: {
    label: 'Linux & Pi',
    prompt: '$',
    steps: [
      {
        title: 'Install Docker',
        code: 'curl -fsSL https://get.docker.com | sudo sh\nsudo usermod -aG docker $USER',
        note: 'Then log out and back in. Skip this if docker compose version already works.',
      },
      {
        title: 'Download Pica',
        code: `mkdir pica && cd pica\n${download('curl')}`,
      },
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
    update: 'docker compose pull && docker compose up -d',
  },
  mac: {
    label: 'macOS',
    prompt: '%',
    steps: [
      {
        title: 'Install Docker Desktop',
        code: 'brew install --cask docker-desktop\nopen -a Docker',
        note: (
          <>
            No Homebrew? <OutLink href="https://www.docker.com/products/docker-desktop/">Download Docker Desktop</OutLink>{' '}
            instead. Wait until it says Docker is running.
          </>
        ),
      },
      {
        title: 'Download Pica',
        code: `mkdir pica && cd pica\n${download('curl')}`,
      },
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
    update: 'docker compose pull && docker compose up -d',
  },
  windows: {
    label: 'Windows',
    prompt: 'PS>',
    steps: [
      {
        title: 'Install Docker Desktop',
        code: 'winget install -e --id Docker.DockerDesktop',
        note: 'Then start Docker Desktop once and let it finish setting up WSL 2. It may ask you to restart.',
      },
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
    update: 'docker compose pull; docker compose up -d',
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
 * Self-hosting, set apart from the rest of the page on the app's ink ground: what it takes, then
 * the exact commands for the visitor's system, each step ready to copy.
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
    <section id="self-host" className="landing-selfhost" aria-labelledby="selfhost-title">
      <div className="landing-selfhost-inner">
        <header className="landing-selfhost-head">
          <p className="landing-kicker">Self-host</p>
          <h2 id="selfhost-title">
            Run it on <mark>your own machine</mark>.
          </h2>
          <p>
            Pica is open source. The same app runs at home for one person, on anything that runs Docker, down to a
            Raspberry Pi, and your record is stored on your own hardware.
          </p>
          <ul className="landing-needs" aria-label="What you need">
            <li>
              <Server size={18} aria-hidden="true" />
              <span>
                <strong>A computer with Docker.</strong> Linux, macOS or Windows; images for amd64, arm64 and armv7.
              </span>
            </li>
            <li>
              <Cpu size={18} aria-hidden="true" />
              <span>
                <strong>Small is fine.</strong> It is built to run on a Raspberry Pi 2.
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
          <div className="landing-systems" role="tablist" aria-label="Your system" onKeyDown={onTabKey}>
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
          <div className="landing-update">
            <h3>Updating later</h3>
            <Commands code={current.update} prompt={current.prompt} />
          </div>
        </div>
      </div>
    </section>
  )
}
