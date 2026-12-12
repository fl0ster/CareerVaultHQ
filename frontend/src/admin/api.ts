/** The managed service's admin console (backend: app/api/routes/admin.py). Administrators only. */
const API = '/api/admin'

export type Invite = {
  id: number
  code: string
  /** LLM tokens the account created with it starts with. */
  token_allowance: number
  note: string | null
  created_at: string
  created_by: string | null
  used_at: string | null
  used_by_username: string | null
}

export type EarlyAccessRequest = {
  id: number
  email: string
  created_at: string
  /** The code generated for this request, if any. */
  invite: Invite | null
}

export type Account = {
  id: number
  username: string
  created_at: string
  /** When the account last signed in. */
  last_seen_at: string | null
  onboarded: boolean
  is_admin: boolean
  /** Every LLM token the account may use; never renews. */
  tokens_granted: number
  tokens_used: number
  /** What those tokens cost, all time (USD). */
  cost_usd: number
}

export type NewInvites = {
  token_allowance: number
  count?: number
  note?: string | null
  /** Generate it for this early-access request (marked as invited). */
  early_access_id?: number
}

async function parse<T>(res: Response): Promise<T> {
  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T
  let message = `HTTP ${res.status}`
  try {
    const detail = (await res.json())?.detail
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') message = detail[0].msg
  } catch {
    // keep the status message
  }
  throw new Error(message)
}

const send = <T>(method: string, path: string, body?: unknown) =>
  fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).then((res) => parse<T>(res))

export const adminApi = {
  accounts: () => send<Account[]>('GET', '/users'),
  grantTokens: (userId: number, tokens: number) => send<Account>('POST', `/users/${userId}/grant`, { tokens }),
  deleteAccount: (userId: number) => send<void>('DELETE', `/users/${userId}`),
  invites: () => send<Invite[]>('GET', '/invites'),
  createInvites: (invites: NewInvites) => send<Invite[]>('POST', '/invites', invites),
  revokeInvite: (id: number) => send<void>('DELETE', `/invites/${id}`),
  earlyAccess: () => send<EarlyAccessRequest[]>('GET', '/early-access'),
  dismissEarlyAccess: (id: number) => send<void>('DELETE', `/early-access/${id}`),
}

export const adminKeys = {
  all: ['admin'] as const,
  accounts: ['admin', 'accounts'] as const,
  invites: ['admin', 'invites'] as const,
  earlyAccess: ['admin', 'early-access'] as const,
}

/** The sign-up page with the code filled in, to send to the invitee. */
export const signupLink = (code: string) => `${window.location.origin}/signup?invite=${encodeURIComponent(code)}`
