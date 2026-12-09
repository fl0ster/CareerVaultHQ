import type { ReactNode } from 'react'
import '../auth/auth.css'
import './onboarding.css'
import ParallaxScene from './ParallaxScene.tsx'
import { STEPS, type StepId, stepIndex } from './steps.ts'

/**
 * The setup wizard's two columns, the sign-in screen's layout: the step's parallax scene on the
 * brand panel, the progress bar and the step's card beside it.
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

/** One segment per step, filled in sun up to and including the step on screen. */
function WizardProgress({ step }: { step: StepId }) {
  const index = stepIndex(step)
  return (
    <div className="wizard-progress">
      <p className="wizard-progress-count">
        Step {index + 1} of {STEPS.length}
      </p>
      <ol>
        {STEPS.map((s, i) => (
          <li
            key={s.id}
            className={`${i <= index ? 'done' : ''}${i === index && i > 0 ? ' fresh' : ''}`}
            aria-current={i === index ? 'step' : undefined}
          >
            <span className="wizard-progress-bar" aria-hidden="true" />
            <span className="wizard-progress-label">{s.label}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}
