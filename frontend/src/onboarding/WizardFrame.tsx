import { type ReactNode, useEffect, useState } from 'react'
import '../auth/auth.css'
import './onboarding.css'
import ParallaxScene from './ParallaxScene.tsx'
import ThemeSwitch from '../shell/ThemeSwitch.tsx'
import { useTheme } from '../shell/useTheme.ts'
import { STEPS, type StepId, stepIndex } from './steps.ts'

/**
 * The setup wizard's two columns, the sign-in screen's layout: the step's parallax scene on the
 * brand panel, the progress and the step's card beside it, the theme switch in its bottom left.
 */
export default function WizardFrame({ step, children }: { step: StepId; children: ReactNode }) {
  const [theme, setTheme] = useTheme()
  return (
    <main className="auth wizard">
      <aside className="auth-brand">
        <ParallaxScene step={stepIndex(step)} />
      </aside>

      <section className="auth-panel">
        <div className="wizard-column">
          <WizardProgress step={step} />
          {children}
        </div>
        {/* Bottom left of the form side, clear of the art */}
        <div className="wizard-theme">
          <ThemeSwitch theme={theme} onChange={setTheme} />
        </div>
      </section>
    </main>
  )
}

/** Where the bar starts, in percent: opening the wizard already counts as progress. */
const HEAD_START = 20

/** Shown last: a new frame (creating the account swaps it) fills on from here, not from 0. */
let shownPercent = 0

/**
 * How far through setup, as one sun bar and a percentage: a head start, then the steps before
 * this one are done (20, 40, 60, 80%).
 */
function WizardProgress({ step }: { step: StepId }) {
  const target = Math.round(HEAD_START + (stepIndex(step) / STEPS.length) * (100 - HEAD_START))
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
