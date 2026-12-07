import { type FormEvent, type ReactNode, useEffect, useState, useSyncExternalStore } from 'react'
import { Eye, EyeOff, LockKeyhole, Sparkles, Workflow } from 'lucide-react'
import Magpie from '../mascot/Magpie.tsx'
import { reportErrors } from '../shell/reportErrors.ts'
import { useIdleTracking } from '../shell/useIdle.ts'
import { type AuthState, authApi } from './api.ts'
import { AuthContext } from './session.ts'
import './auth.css'

/** Shows the app to a signed-in user, and the sign-in (or first-visit setup) screen otherwise. */
export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    authApi.state().then(setState, () => setFailed(true))
  }, [])

  const signedIn = state !== null && state.username !== null
  const managed = state?.managed ?? false
  useEffect(() => {
    if (signedIn && managed) reportErrors()
  }, [signedIn, managed])
  // A forgotten tab must not keep the managed service's database awake (shell/useIdle.ts).
  useIdleTracking(signedIn && managed)

  if (failed) {
    return (
      <main className="auth auth-solo">
        <p className="error" role="alert">
          Could not reach the server. Reload the page to try again.
        </p>
      </main>
    )
  }
  if (state === null) return null
  if (state.username !== null) return <AuthContext.Provider value={state}>{children}</AuthContext.Provider>
  return <SignIn state={state} onSignedIn={setState} />
}

/** Matches the desktop breakpoint in auth.css: the bird gets bigger there. */
const wideQuery = '(min-width: 860px)'
function subscribeWide(cb: () => void) {
  const mq = window.matchMedia(wideQuery)
  mq.addEventListener('change', cb)
  return () => mq.removeEventListener('change', cb)
}
const isWide = () => window.matchMedia(wideQuery).matches

function SignIn({ state, onSignedIn }: { state: AuthState; onSignedIn: (s: AuthState) => void }) {
  // Self-hosted with no account yet, only creating it makes sense; managed, either.
  const [register, setRegister] = useState(state.setup)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [invite, setInvite] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const wide = useSyncExternalStore(subscribeWide, isWide)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onSignedIn(await authApi.signIn(register, username, password, invite))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setBusy(false)
    }
  }

  const title = state.setup ? 'Create your account' : register ? 'Create an account' : 'Welcome back'
  const lede = state.setup
    ? 'This install has no account yet. The one you create now is the only one, and it keeps everyone else on your network out.'
    : register
      ? 'Set up your account to start organising your search.'
      : 'Sign in to pick up where you left off.'

  return (
    <main className="auth">
      <aside className="auth-brand">
        <div className="auth-brand-stage" aria-hidden="true">
          <Magpie size={wide ? 184 : 96} />
        </div>
        <div className="auth-brand-copy">
          <h2>
            Your job search organised. <em>Fully yours.</em>
          </h2>
          <ul>
            <li>
              <Workflow size={16} aria-hidden="true" /> Every application, interview and offer in one place
            </li>
            <li>
              <Sparkles size={16} aria-hidden="true" /> Jobs matched and CVs tailored to you
            </li>
            <li>
              <LockKeyhole size={16} aria-hidden="true" />{' '}
              {state.managed ? 'Your data is private to your account' : 'Your data stays on your own install'}
            </li>
          </ul>
        </div>
      </aside>

      <section className="auth-panel">
        <form className="auth-card" onSubmit={submit}>
          <header>
            <h1>{title}</h1>
            <p className="auth-note">{lede}</p>
          </header>
          <label>
            Username
            <input
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              maxLength={64}
              required
              autoFocus
            />
          </label>
          <label>
            Password
            <span className="auth-password">
              <input
                type={showPassword ? 'text' : 'password'}
                autoComplete={register ? 'new-password' : 'current-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                minLength={register ? 8 : undefined}
                maxLength={256}
                required
              />
              <button
                type="button"
                className="auth-reveal"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </span>
            {register && <span className="auth-hint">At least 8 characters.</span>}
          </label>
          {register && state.invite_required && (
            <label>
              Invite code
              <input
                autoComplete="off"
                value={invite}
                onChange={(e) => setInvite(e.target.value)}
                maxLength={128}
                required
              />
              <span className="auth-hint">Pica is invite-only for now.</span>
            </label>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="auth-submit" disabled={busy}>
            {busy ? 'One moment…' : register ? 'Create account' : 'Sign in'}
          </button>
          {state.managed && !state.signup && !register && (
            <p className="auth-switch">New accounts are closed for now.</p>
          )}
          {state.signup && (
            <p className="auth-switch">
              {register ? 'Already have an account?' : 'New to Pica?'}{' '}
              <button type="button" className="auth-link" onClick={() => setRegister(!register)}>
                {register ? 'Sign in' : 'Create an account'}
              </button>
            </p>
          )}
        </form>
      </section>
    </main>
  )
}
