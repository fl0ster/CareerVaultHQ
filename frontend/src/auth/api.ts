/** Sign-in (backend: app/api/auth.py). The session is an HttpOnly cookie the browser sends itself. */
export type AuthState = {
  /** The signed-in user, or null. */
  username: string | null
  /** Self-hosted with no account yet: this visit creates it. */
  setup: boolean
  /** Anyone can create an account (the managed service). */
  signup: boolean
  /** The signed-in user finished the setup wizard; until then the app opens on it. */
  onboarded: boolean
  /** Signing up needs an invite code; without one, people can ask for early access. */
  invite_only: boolean
  /** The signed-in user may open the admin console (managed service only). */
  admin: boolean
}

async function post(path: string, body?: unknown): Promise<Response> {
  return fetch(`/api/auth/${path}`, {
    method: 'POST',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
}

/** The server's message for a failed request (FastAPI's `detail`), or a fallback. */
async function failure(res: Response): Promise<Error> {
  const body = await res.json().catch(() => null)
  const detail = body?.detail
  if (typeof detail === 'string') return new Error(detail)
  if (res.status === 422) return new Error('Passwords need at least 8 characters.')
  return new Error(`Something went wrong (HTTP ${res.status}).`)
}

export const authApi = {
  state: async (): Promise<AuthState> => {
    const res = await fetch('/api/auth/state')
    if (!res.ok) throw await failure(res)
    return (await res.json()) as AuthState
  },
  /** Sign in, or (register) create the account and sign it in; `inviteCode` while sign-up is invite only. */
  signIn: async (register: boolean, username: string, password: string, inviteCode?: string): Promise<AuthState> => {
    const body = register && inviteCode ? { username, password, invite_code: inviteCode } : { username, password }
    const res = await post(register ? 'register' : 'login', body)
    if (!res.ok) throw await failure(res)
    return (await res.json()) as AuthState
  },
  /** Leave an e-mail address for an invite. The same answer whether or not it was on the list. */
  requestEarlyAccess: async (email: string): Promise<void> => {
    const res = await post('early-access', { email })
    if (!res.ok) {
      const body = await res.json().catch(() => null)
      throw new Error(typeof body?.detail === 'string' ? body.detail : 'Enter a valid e-mail address.')
    }
  },
  /** The setup wizard is done: from now on the app opens on the dashboard. */
  finishOnboarding: async (): Promise<AuthState> => {
    const res = await post('onboarded')
    if (!res.ok) throw await failure(res)
    return (await res.json()) as AuthState
  },
  logout: async (): Promise<void> => {
    await post('logout')
  },
}

/**
 * When the session ends while the app is open (expired, signed out elsewhere, password reset),
 * API calls start failing with 401: reload, which shows the sign-in screen. Saves every page's
 * API module from handling it.
 */
export function reloadWhenSignedOut(): void {
  const original = window.fetch
  window.fetch = async (input, init) => {
    const res = await original(input, init)
    const url = typeof input === 'string' ? input : input instanceof URL ? input.pathname : input.url
    if (res.status === 401 && url.includes('/api/') && !url.includes('/api/auth/')) window.location.reload()
    return res
  }
}
