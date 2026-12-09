import { type ReactNode, useEffect, useState } from 'react'
import '../auth/auth.css'
import './onboarding.css'
import ParallaxScene from './ParallaxScene.tsx'
import ThemeSwitch from '../shell/ThemeSwitch.tsx'
import { useTheme } from '../shell/useTheme.ts'
import { STEPS, type StepId, stepIndex } from './steps.ts'

/**
 * The setup wizard's two columns, the sign-in screen's layout: the step's parallax scene on the
 * brand panel, the progress (with the theme switch) and the step's card beside it.
 */
export default function WizardFrame({ step, children }: { step: StepId; children: ReactNode }) {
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
      </section>
    </main>
  )
}

/** Shown last: a new frame (creating the account swaps it) fills on from here, not from 0. */
let shownPercent = 0

/**
 * How far through setup, as one sun bar and a percentage: the steps before this one are done.
 * The theme switch sits on the same line, so it is in reach from the first step.
 */
function WizardProgress({ step }: { step: StepId }) {
  const target = Math.round((stepIndex(step) / STEPS.length) * 100)
  const [percent, setPercent] = useState(shownPercent)
  const [theme, setTheme] = useTheme()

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
      <div className="wizard-progress-head">
        <p className="wizard-progress-count">
          <strong>{target}%</strong> complete
        </p>
        <ThemeSwitch theme={theme} onChange={setTheme} />
      </div>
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
