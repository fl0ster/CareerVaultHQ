import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import OnboardingWizard from '../onboarding/OnboardingWizard.tsx'
import WizardFrame from '../onboarding/WizardFrame.tsx'
import ErrorState from '../mascot/ErrorState.tsx'
import { getExtensions } from '../extensions.ts'
import { type AuthState, authApi } from './api.ts'
import { APP, LOGIN, ROOT, go, usePath } from './path.ts'
import { Redirect } from './PathLink.tsx'
import { AuthContext } from './session.ts'
import '../updates/updates.css'
import './auth.css'

/**
 * Picks what each top-level path shows from the sign-in state:
 * - `/`: on to the app, or to sign-in.
 * - `/login`: the sign-in form; on an install with no account yet, it creates the one account.
 * - `/app#…`: the app, for a signed-in user. A new account goes through the setup wizard first:
 *   creating the account is its first step, the rest (CV, details, work history) follow until
 *   the user finishes it.
 * A build that wraps the app can add paths of its own (`authRoutes`, see extensions.ts).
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
  return <AuthContext value={state}>{route(path, state, setState, children)}</AuthContext>
}

function route(path: string, state: AuthState, setState: (s: AuthState) => void, children: ReactNode): ReactNode {
  const signedIn = state.username !== null
  // A fresh sign-in always lands on the dashboard, not on whatever page the URL last held.
  const signedInNow = (s: AuthState) => {
    setState(s)
    go(APP, { replace: true })
  }
  const custom = getExtensions().authRoutes?.(path, { state, setState, signedIn: signedInNow })
  if (custom !== undefined) return custom
  switch (path) {
    case ROOT:
      // An old bookmark from before the app moved to /app (`/#/jobs`).
      if (window.location.hash.startsWith('#/')) return <Redirect to={APP + window.location.hash} />
      return <Redirect to={signedIn ? APP : LOGIN} />
    case LOGIN:
      if (signedIn) return <Redirect to={APP} />
      return <SignIn register={state.setup} onSignedIn={signedInNow} />
    case APP:
      if (!signedIn) return <Redirect to={LOGIN} />
      if (!state.onboarded) return <OnboardingWizard onDone={() => setState({ ...state, onboarded: true })} />
      return children
    default:
      return <Redirect to={ROOT} />
  }
}

function SignIn({
  register,
  onSignedIn,
}: {
  /** Create the install's one account (none exists yet). */
  register: boolean
  onSignedIn: (s: AuthState) => void
}) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [forgot, setForgot] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onSignedIn(await authApi.signIn(register, username, password))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setBusy(false)
    }
  }

  const form = (
    <form className="auth-card" onSubmit={submit}>
      <header>
        <h1>{register ? 'Create your account' : 'Welcome back'}</h1>
        {register && (
          <p className="auth-note">
            This install has no account yet. The one you create now is the only one, and it keeps everyone else on
            your network out.
          </p>
        )}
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
      {forgot && <ForgotPassword onClose={() => setForgot(false)} />}
    </form>
  )

  // Creating the account is the setup wizard's first step; signing in shares its frame.
  return <WizardFrame step={register ? 'account' : 'sign-in'}>{form}</WizardFrame>
}

/** How to get back in: the server's reset-password command. */
function ForgotPassword({ onClose }: { onClose: () => void }) {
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
      <p>
        On the machine running Pica, in the folder with your <code>docker-compose.yml</code>, run:
      </p>
      <p className="update-command">
        <code>docker compose exec pica python -m app.services.auth reset-password &lt;username&gt;</code>
      </p>
      <p className="update-note muted">It prints a new password and signs every browser out. Sign in with it.</p>
      <div className="update-buttons">
        <button type="button" className="primary" autoFocus onClick={onClose}>
          Got it
        </button>
      </div>
    </dialog>
  )
}
