import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import OnboardingWizard from '../onboarding/OnboardingWizard.tsx'
import WizardFrame from '../onboarding/WizardFrame.tsx'
import ErrorState from '../mascot/ErrorState.tsx'
import Landing from '../landing/Landing.tsx'
import { type AuthState, authApi } from './api.ts'
import { STRENGTH_LABEL, passwordStrength } from './passwordStrength.ts'
import { ABOUT, APP, LANDING, LOGIN, SIGNUP, go, usePath } from './path.ts'
import { PathLink, Redirect } from './PathLink.tsx'
import '../updates/updates.css'
import './auth.css'

/**
 * Picks what each top-level path shows from the sign-in state:
 * - `/`: the landing page (managed service, signed out); otherwise on to the app or sign-in.
 * - `/about`: the landing page for anyone, signed in or not (managed only).
 * - `/login`, `/signup` (managed only): the sign-in form, creating an account on the latter.
 * - `/app#…`: the app, for a signed-in user. A new account goes through the setup wizard first:
 *   creating the account is its first step, the rest (CV, details, work history) follow until
 *   the user finishes it.
 * A self-hosted install has no pitch page: `/` goes straight to sign-in, then the app.
 */
export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState | null>(null)
  const [failed, setFailed] = useState(false)
  // Bumped by Try again; the state is (re)loaded on every change.
  const [attempt, setAttempt] = useState(0)
  const path = usePath()

  useEffect(() => {
    authApi.state().then(
      (s) => {
        setFailed(false)
        setState(s)
      },
      () => setFailed(true),
    )
  }, [attempt])

  if (failed) {
    return (
      <main>
        <ErrorState
          variant="screen"
          title="Pica can't reach the server"
          errors="Check that the server is running and your connection is up, then try again."
          onRetry={() => setAttempt((a) => a + 1)}
        />
      </main>
    )
  }
  if (state === null) return null
  return route(path, state, setState, children)
}

function route(path: string, state: AuthState, setState: (s: AuthState) => void, children: ReactNode): ReactNode {
  const managed = state.signup
  const signedIn = state.username !== null
  switch (path) {
    case LANDING:
      // An old bookmark from before the app moved to /app (`/#/jobs`).
      if (window.location.hash.startsWith('#/')) return <Redirect to={APP + window.location.hash} />
      if (signedIn) return <Redirect to={APP} />
      return managed ? <Landing signedIn={false} /> : <Redirect to={LOGIN} />
    case ABOUT:
      return managed ? <Landing signedIn={signedIn} /> : <Redirect to={LANDING} />
    case LOGIN:
    case SIGNUP: {
      if (signedIn) return <Redirect to={APP} />
      if (path === SIGNUP && !managed) return <Redirect to={LOGIN} />
      // A fresh sign-in always lands on the dashboard, not on whatever page the URL last held.
      const signedInNow = (s: AuthState) => {
        setState(s)
        go(APP, { replace: true })
      }
      return <SignIn state={state} register={path === SIGNUP || state.setup} onSignedIn={signedInNow} />
    }
    case APP:
      if (!signedIn) return <Redirect to={LOGIN} />
      if (!state.onboarded) return <OnboardingWizard onDone={() => setState({ ...state, onboarded: true })} />
      return children
    default:
      return <Redirect to={LANDING} />
  }
}

function SignIn({
  state,
  register,
  onSignedIn,
}: {
  state: AuthState
  /** Create an account: on /signup, or self-hosted with no account yet. */
  register: boolean
  onSignedIn: (s: AuthState) => void
}) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [forgot, setForgot] = useState(false)

  // A new account on the managed service: typed twice, with a strength meter. (Self-hosted setup
  // keeps the single field; its owner can reset the password from the server.)
  const careful = register && state.signup
  const strength = passwordStrength(password)
  // Only once the second entry is as long as the first, so it doesn't nag mid-typing.
  const mismatch = careful && repeat.length > 0 && repeat.length >= password.length && repeat !== password

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (careful && repeat !== password) {
      setError("The passwords don't match.")
      return
    }
    setBusy(true)
    setError(null)
    try {
      onSignedIn(await authApi.signIn(register, username, password))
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
      : null

  const form = (
    <form className="auth-card" onSubmit={submit}>
      <header>
        <h1>{title}</h1>
        {lede && <p className="auth-note">{lede}</p>}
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
        {careful && password ? (
          <span className={`auth-strength strength-${strength}`} id="password-strength">
            <span className="auth-strength-bar" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            {STRENGTH_LABEL[strength]}
            {strength === 0 && ': at least 8 characters'}
          </span>
        ) : (
          register && <span className="auth-hint">At least 8 characters.</span>
        )}
      </label>
      {careful && (
        <label>
          Repeat password
          <input
            type={showPassword ? 'text' : 'password'}
            autoComplete="new-password"
            value={repeat}
            onChange={(e) => {
              setRepeat(e.target.value)
              setError(null)
            }}
            maxLength={256}
            required
            aria-invalid={mismatch || undefined}
            aria-describedby={mismatch ? 'password-mismatch' : undefined}
          />
          {mismatch && (
            <span className="auth-hint auth-mismatch" id="password-mismatch">
              Doesn&rsquo;t match the password above.
            </span>
          )}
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
      {!register && (
        <p className="auth-forgot">
          <button type="button" className="auth-link" onClick={() => setForgot(true)}>
            Forgot password?
          </button>
        </p>
      )}
      {forgot && <ForgotPassword managed={state.signup} onClose={() => setForgot(false)} />}
      {state.signup && (
        <p className="auth-switch">
          {register ? 'Already have an account?' : 'New to Pica?'}{' '}
          <PathLink to={register ? LOGIN : SIGNUP} className="auth-link">
            {register ? 'Sign in' : 'Create an account'}
          </PathLink>
        </p>
      )}
    </form>
  )

  // Creating the account is the setup wizard's first step; signing in shares its frame.
  return <WizardFrame step={register ? 'account' : 'sign-in'}>{form}</WizardFrame>
}

/**
 * How to get back in. Self-hosted: the server's reset-password command. Managed (anyone can sign
 * up): a placeholder until there is an email reset flow.
 */
function ForgotPassword({ managed, onClose }: { managed: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      className="update-dialog"
      aria-labelledby="forgot-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose()
      }}
    >
      <h2 id="forgot-title">Forgot your password?</h2>
      {managed ? (
        <p>Resetting your password here is coming soon. Until then, contact support to get back into your account.</p>
      ) : (
        <>
          <p>
            On the machine running Pica, in the folder with your <code>docker-compose.yml</code>, run:
          </p>
          <p className="update-command">
            <code>docker compose exec careervaulthq python -m app.services.auth reset-password &lt;username&gt;</code>
          </p>
          <p className="update-note muted">It prints a new password and signs every browser out. Sign in with it.</p>
        </>
      )}
      <div className="update-buttons">
        <button type="button" className="primary" autoFocus onClick={onClose}>
          Got it
        </button>
      </div>
    </dialog>
  )
}
