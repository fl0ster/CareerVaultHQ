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

/** One page of a list (`offset`/`limit`), with how many there are in all. */
export type Page<T> = {
  items: T[]
  total: number
  offset: number
  limit: number
  has_more: boolean
}

export type InvitePage = Page<Invite> & {
  /** Unused codes in all, not only on this page. */
  unused: number
}

export type EarlyAccessPage = Page<EarlyAccessRequest> & {
  /** Requests without a code yet, in all. */
  waiting: number
}

export const PAGE_SIZE = 50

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

const paged = (path: string, offset: number) => `${path}?offset=${offset}&limit=${PAGE_SIZE}`

export const adminApi = {
  accounts: (offset = 0) => send<Page<Account>>('GET', paged('/users', offset)),
  grantTokens: (userId: number, tokens: number) => send<Account>('POST', `/users/${userId}/grant`, { tokens }),
  deleteAccount: (userId: number) => send<void>('DELETE', `/users/${userId}`),
  invites: (offset = 0) => send<InvitePage>('GET', paged('/invites', offset)),
  createInvites: (invites: NewInvites) => send<Invite[]>('POST', '/invites', invites),
  revokeInvite: (id: number) => send<void>('DELETE', `/invites/${id}`),
  earlyAccess: (offset = 0) => send<EarlyAccessPage>('GET', paged('/early-access', offset)),
  dismissEarlyAccess: (id: number) => send<void>('DELETE', `/early-access/${id}`),
}

export const adminKeys = {
  all: ['admin'] as const,
  accounts: (offset: number) => ['admin', 'accounts', offset] as const,
  invites: (offset: number) => ['admin', 'invites', offset] as const,
  earlyAccess: (offset: number) => ['admin', 'early-access', offset] as const,
}

/** The sign-up page with the code filled in, to send to the invitee. */
export const signupLink = (code: string) => `${window.location.origin}/signup?invite=${encodeURIComponent(code)}`
