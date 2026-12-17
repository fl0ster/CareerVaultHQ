import { type ReactNode, useEffect, useState } from 'react'
import '../auth/auth.css'
import './onboarding.css'
import logo from '../assets/brand/logo.png'
import ParallaxScene, { SIGN_IN_SCENE } from './ParallaxScene.tsx'
import ThemeSwitch from '../shell/ThemeSwitch.tsx'
import { PathLink } from '../auth/PathLink.tsx'
import { usePrefersDark, useTheme } from '../shell/useTheme.ts'
import { STEPS, type StepId, stepIndex } from './steps.ts'

/**
 * The setup wizard's two columns, also the sign-in screen's: the step's parallax scene on the
 * brand panel (painted for the theme showing), the progress and the step's card beside it, the
 * theme switch in its bottom left.
 * Signing in has its own scene and no progress. With `brandHref`, the mark links there.
 */
export default function WizardFrame({
  step,
  complete = false,
  brandHref,
  children,
}: {
  step: StepId | 'sign-in'
  /** Setup is finished: the bar shows 100%. */
  complete?: boolean
  /** Where the mark top left leads, if anywhere (a top-level path). */
  brandHref?: string
  children: ReactNode
}) {
  const [theme, setTheme] = useTheme()
  const prefersDark = usePrefersDark()
  const mode = theme === 'system' ? (prefersDark ? 'dark' : 'light') : theme
  const brand = (
    <>
      <img src={logo} alt="" />
      PICA
    </>
  )
  return (
    <main className={step === 'sign-in' ? 'auth wizard wizard-sign-in' : 'auth wizard'}>
      <aside className="auth-brand">
        <ParallaxScene step={step === 'sign-in' ? SIGN_IN_SCENE : stepIndex(step)} mode={mode} />
        {brandHref ? (
          <PathLink to={brandHref} className="wizard-brand" aria-label="Pica, home">
            {brand}
          </PathLink>
        ) : (
          <p className="wizard-brand">{brand}</p>
        )}
      </aside>

      <section className="auth-panel">
        <div className="wizard-column">
          {step !== 'sign-in' && <WizardProgress step={step} complete={complete} />}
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
