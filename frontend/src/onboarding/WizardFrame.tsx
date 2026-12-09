import { type ReactNode, useEffect, useState } from 'react'
import { FolderKanban, HardDrive, Sparkles } from 'lucide-react'
import '../auth/auth.css'
import './onboarding.css'
import logo from '../assets/brand/logo.png'
import ParallaxScene, { SIGN_IN_SCENE } from './ParallaxScene.tsx'
import ThemeSwitch from '../shell/ThemeSwitch.tsx'
import { useTheme } from '../shell/useTheme.ts'
import { STEPS, type StepId, stepIndex } from './steps.ts'

/**
 * The setup wizard's two columns, also the sign-in screen's: the step's parallax scene on the
 * brand panel, the progress and the step's card beside it, the theme switch in its bottom left.
 * Signing in has its own scene and no progress.
 */
export default function WizardFrame({
  step,
  complete = false,
  children,
}: {
  step: StepId | 'sign-in'
  /** Setup is finished: the bar shows 100%. */
  complete?: boolean
  children: ReactNode
}) {
  const [theme, setTheme] = useTheme()
  return (
    <main className="auth wizard">
      <aside className="auth-brand">
        <ParallaxScene step={step === 'sign-in' ? SIGN_IN_SCENE : stepIndex(step)} />
        <p className="wizard-brand">
          <img src={logo} alt="" />
          PICA
        </p>
      </aside>

      <section className="auth-panel">
        <div className="wizard-column">
          {step !== 'sign-in' && <WizardProgress step={step} complete={complete} />}
          {children}
        </div>
        {/* The form side's bottom row: the theme switch left, clear of the art; on the sign-in
            screen, what the portal is for on the right */}
        <div className="wizard-foot">
          <ThemeSwitch theme={theme} onChange={setTheme} />
          {step === 'sign-in' && <PortalPitch />}
        </div>
      </section>
    </main>
  )
}

/** What the portal does, for someone at the sign-in screen: desktop only, a phone has no room. */
function PortalPitch() {
  return (
    <aside className="wizard-pitch" aria-label="About PICA">
      <p className="wizard-pitch-title">Your job search organised. Fully yours.</p>
      <ul>
        <li>
          <FolderKanban aria-hidden="true" />
          Every application, interview and offer in one place
        </li>
        <li>
          <Sparkles aria-hidden="true" />
          Jobs matched and CVs tailored to you
        </li>
        <li>
          <HardDrive aria-hidden="true" />
          Your data stays on your own install
        </li>
      </ul>
    </aside>
  )
}

/** Where the bar starts, in percent: opening the wizard already counts as progress. */
const HEAD_START = 20

/** Shown last: a new frame (creating the account swaps it) fills on from here, not from 0. */
let shownPercent = 0

/**
 * How far through setup, as one sun bar and a percentage: a head start, then the steps before
 * this one are done (20, 40, 60, 80%), and 100% on the finish screen.
 */
function WizardProgress({ step, complete }: { step: StepId; complete: boolean }) {
  const target = complete
    ? 100
    : Math.round(HEAD_START + (stepIndex(step) / STEPS.length) * (100 - HEAD_START))
  const [percent, setPercent] = useState(shownPercent)

  useEffect(() => {
    shownPercent = target
    // Two frames: the starting width has to be drawn once for the fill to animate from it.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => setPercent(target))
    })
    return () => cancelAnimationFrame(frame)
  }, [target])

  return (
    <div className="wizard-progress">
      <p className="wizard-progress-count">
        <strong>{target}%</strong> complete
      </p>
      <div
        className="wizard-progress-bar"
        role="progressbar"
        aria-label="Setup progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={target}
      >
        <span style={{ scale: `${percent / 100} 1` }} />
      </div>
    </div>
  )
}
