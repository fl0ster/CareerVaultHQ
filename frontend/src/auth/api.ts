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
  /** Sign in, or (register) create the account and sign it in. */
  signIn: async (register: boolean, username: string, password: string): Promise<AuthState> => {
    const res = await post(register ? 'register' : 'login', { username, password })
    if (!res.ok) throw await failure(res)
    return (await res.json()) as AuthState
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
