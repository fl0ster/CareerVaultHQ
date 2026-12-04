import { type FormEvent, type ReactNode, useEffect, useState } from 'react'
import Magpie from '../mascot/Magpie.tsx'
import { type AuthState, authApi } from './api.ts'
import './auth.css'

/** Shows the app to a signed-in user, and the sign-in (or first-visit setup) screen otherwise. */
export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    authApi.state().then(setState, () => setFailed(true))
  }, [])

  if (failed) {
    return (
      <main className="auth">
        <p className="error" role="alert">
          Could not reach the server. Reload the page to try again.
        </p>
      </main>
    )
  }
  if (state === null) return null
  if (state.username !== null) return children
  return <SignIn state={state} onSignedIn={setState} />
}

function SignIn({ state, onSignedIn }: { state: AuthState; onSignedIn: (s: AuthState) => void }) {
  // Self-hosted with no account yet, only creating it makes sense; managed, either.
  const [register, setRegister] = useState(state.setup)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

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

  const title = state.setup ? 'Create your account' : register ? 'Create an account' : 'Sign in'
  return (
    <main className="auth">
      <form className="auth-card" onSubmit={submit}>
        <Magpie head size={48} />
        <h1>{title}</h1>
        {state.setup && (
          <p className="auth-note">
            This install has no account yet. The one you create now is the only one, and it keeps everyone else on
            your network out.
          </p>
        )}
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
          <input
            type="password"
            autoComplete={register ? 'new-password' : 'current-password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={register ? 8 : undefined}
            maxLength={256}
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy}>
          {busy ? 'One moment…' : register ? 'Create account' : 'Sign in'}
        </button>
        {state.signup && (
          <button type="button" className="secondary" onClick={() => setRegister(!register)}>
            {register ? 'I have an account' : 'Create an account'}
          </button>
        )}
      </form>
    </main>
  )
}
