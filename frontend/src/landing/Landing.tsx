import { BriefcaseBusiness, FileText, Send } from 'lucide-react'
import logo from '../assets/brand/logo.png'
import { APP, LOGIN, SIGNUP } from '../auth/path.ts'
import { PathLink } from '../auth/PathLink.tsx'
import Magpie from '../mascot/Magpie.tsx'
import ThemeSwitch from '../shell/ThemeSwitch.tsx'
import { useTheme } from '../shell/useTheme.ts'
import './landing.css'

const POINTS = [
  {
    icon: BriefcaseBusiness,
    title: 'Keep your whole career',
    text: 'Log positions, achievements and a work journal as they happen, all of it, unfiltered. The record outlives any one job search.',
  },
  {
    icon: FileText,
    title: 'A focused CV for every job',
    text: 'When you apply, Pica trims the full record down to a clean CV tailored to that listing, instead of one generic CV for all of them.',
  },
  {
    icon: Send,
    title: 'The search in one place',
    text: 'Jobs found and scored for you, then applications, interviews and offers tracked through every stage. Background work and AI costs stay visible.',
  },
]

/**
 * The public page of the managed service: what Pica is, for people deciding whether to use it.
 * Makes no calls of its own. Signed in (on /about) it offers the way back into the app instead
 * of sign-in. A placeholder until there is a proper one.
 */
export default function Landing({ signedIn }: { signedIn: boolean }) {
  const [theme, setTheme] = useTheme()
  return (
    <div className="landing">
      <header className="landing-bar">
        <p className="landing-brand">
          <img src={logo} alt="" />
          Pica
        </p>
        <nav className="landing-actions" aria-label="Account">
          {signedIn ? (
            <PathLink to={APP} className="button primary">
              Open Pica
            </PathLink>
          ) : (
            <>
              <PathLink to={LOGIN} className="button secondary">
                Sign in
              </PathLink>
              <PathLink to={SIGNUP} className="button primary">
                Create account
              </PathLink>
            </>
          )}
        </nav>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-copy">
            <h1>
              Your job search organised. <em>Fully yours.</em>
            </h1>
            <p className="landing-lede">
              Pica is a vault for your whole career, and the job-search pipeline that draws on it. Keep a complete
              record of your work, then let Pica find jobs, write a tailored CV for each one and track every
              application to an offer.
            </p>
            <div className="landing-cta">
              {signedIn ? (
                <PathLink to={APP} className="button primary">
                  Open Pica
                </PathLink>
              ) : (
                <>
                  <PathLink to={SIGNUP} className="button primary">
                    Create account
                  </PathLink>
                  <PathLink to={LOGIN} className="button secondary">
                    Sign in
                  </PathLink>
                </>
              )}
            </div>
          </div>
          <div className="landing-stage" aria-hidden="true">
            <Magpie size={160} />
          </div>
        </section>

        <section className="landing-points" aria-label="What Pica does">
          {POINTS.map(({ icon: Icon, title, text }) => (
            <article key={title}>
              <Icon size={22} strokeWidth={1.8} aria-hidden="true" />
              <h2>{title}</h2>
              <p>{text}</p>
            </article>
          ))}
        </section>
      </main>

      <footer className="landing-foot">
        <span>Pica · open source under GPL-3.0</span>
        <ThemeSwitch theme={theme} onChange={setTheme} />
      </footer>
    </div>
  )
}
