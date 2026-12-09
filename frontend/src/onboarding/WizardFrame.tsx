import type { ReactNode } from 'react'
import '../auth/auth.css'
import './onboarding.css'
import ParallaxScene from './ParallaxScene.tsx'
import { STEPS, type StepId, stepIndex } from './steps.ts'

/**
 * The setup wizard's two columns, the sign-in screen's layout: the step's magpie scene on the
 * ink brand panel, the progress bar and the step's card beside it. Creating the account has a
 * layered forest scene filling the panel instead, with no copy.
 */
export default function WizardFrame({ step, children }: { step: StepId; children: ReactNode }) {
  const current = STEPS[stepIndex(step)]
  return (
    <main className="auth wizard">
      {step === 'account' ? (
        <aside className="auth-brand wizard-parallax">
          <ParallaxScene />
        </aside>
      ) : (
        <aside className="auth-brand">
          {/* Every scene is in the page, so moving on crossfades without waiting for an image. */}
          <div className="auth-brand-stage wizard-stage" aria-hidden="true">
            {STEPS.map((s) => (
              <img key={s.id} src={s.art} alt="" className={s.id === step ? 'on' : undefined} />
            ))}
          </div>
          <div className="auth-brand-copy" key={step}>
            <h2>{current.heading}</h2>
            <p>{current.blurb}</p>
          </div>
        </aside>
      )}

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
