const API = '/api/openrouter'

export type LlmUnavailableReason = 'no_key' | 'allowance_exhausted'

/** Self-hosted: a monthly USD cap the user sets. Managed: tokens an administrator grants, which never renew. */
export type AllowanceMode = 'monthly_usd' | 'tokens'

/** `GET /api/openrouter/status`: whether LLM features can be used, and the monthly allowance. */
export type LlmStatus = {
  available: boolean
  reason: LlmUnavailableReason | null
  /** Why the LLM is unavailable, for the user. */
  message: string | null
  allowance_enabled: boolean
  /** Kept while the allowance is off. */
  monthly_limit_usd: number | null
  /** Spend since the start of this calendar month (UTC). */
  spent_usd: number
  /** When the month's spend starts again from zero. */
  resets_at: string
  /** The user may change the allowance (self-hosted); in the managed service an administrator sets it. */
  editable: boolean
  mode: AllowanceMode
  /** Managed: every LLM token the account may use. */
  tokens_granted: number | null
  /** Managed: every LLM token the account has used. */
  tokens_used: number
}

export type AllowanceUpdate = {
  enabled: boolean
  /** Omitted or null keeps the stored amount. */
  monthly_limit_usd?: number | null
}

async function parse<T>(res: Response): Promise<T> {
  if (res.ok) return (await res.json()) as T
  let message = `HTTP ${res.status}`
  try {
    const detail = (await res.json())?.detail
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail) && typeof detail[0]?.msg === 'string') message = detail[0].msg
  } catch {
    /* non-JSON error body, keep the HTTP status message */
  }
  throw new Error(message)
}

export const llmApi = {
  status: (signal?: AbortSignal) => fetch(`${API}/status`, { signal }).then((r) => parse<LlmStatus>(r)),
  saveAllowance: (update: AllowanceUpdate) =>
    fetch(`${API}/allowance`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    }).then((r) => parse<LlmStatus>(r)),
}
