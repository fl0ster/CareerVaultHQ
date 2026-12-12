import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Check, Copy, Inbox, KeyRound, Mail, Trash2, UsersRound } from 'lucide-react'
import logo from '../assets/brand/logo.png'
import { APP } from '../auth/path.ts'
import { PathLink } from '../auth/PathLink.tsx'
import { useAuth } from '../auth/session.ts'
import { formatCount, formatUsd } from '../cost/format.ts'
import {
  type Account,
  type EarlyAccessPage,
  type EarlyAccessRequest,
  type InvitePage,
  PAGE_SIZE,
  type Page,
  adminApi,
  adminKeys,
  signupLink,
} from './api.ts'
import './admin.css'

type Tab = 'accounts' | 'invites' | 'early-access'

const TOKEN_PRESETS = [50_000, 200_000, 1_000_000]
const DEFAULT_ALLOWANCE = 200_000

const message = (err: unknown) => (err instanceof Error ? err.message : String(err))

const day = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '—'

/**
 * The managed service's admin console (`/admin`, administrators only): the accounts with the
 * tokens they were granted and have used, the invite codes that let people sign up, and the
 * early-access requests of people without one. Tokens never renew; only a grant here adds to them.
 */
export default function AdminConsole() {
  const auth = useAuth()
  const [tab, setTab] = useState<Tab>('accounts')
  // Each list is paged; the previous page stays on screen while the next one loads.
  const [offsets, setOffsets] = useState<Record<Tab, number>>({ accounts: 0, invites: 0, 'early-access': 0 })
  const goTo = (id: Tab) => (offset: number) => setOffsets((all) => ({ ...all, [id]: offset }))
  const accounts = useQuery({
    queryKey: adminKeys.accounts(offsets.accounts),
    queryFn: () => adminApi.accounts(offsets.accounts),
    placeholderData: keepPreviousData,
  })
  const invites = useQuery({
    queryKey: adminKeys.invites(offsets.invites),
    queryFn: () => adminApi.invites(offsets.invites),
    placeholderData: keepPreviousData,
  })
  const requests = useQuery({
    queryKey: adminKeys.earlyAccess(offsets['early-access']),
    queryFn: () => adminApi.earlyAccess(offsets['early-access']),
    placeholderData: keepPreviousData,
  })

  const unused = invites.data?.unused
  const waiting = requests.data?.waiting
  // Sun counts what needs doing (unused codes, waiting requests); the accounts total is just a number.
  const tabs: { id: Tab; label: string; icon: typeof UsersRound; count?: number; quiet?: boolean }[] = [
    { id: 'accounts', label: 'Accounts', icon: UsersRound, count: accounts.data?.total, quiet: true },
    { id: 'invites', label: 'Invite codes', icon: KeyRound, count: unused },
    { id: 'early-access', label: 'Early access', icon: Inbox, count: waiting },
  ]

  return (
    <div className="admin">
      <header className="admin-top">
        <span className="admin-brand">
          <img src={logo} alt="" width={28} height={28} />
          Pica <span className="admin-brand-tag">Admin</span>
        </span>
        <span className="admin-top-end">
          {auth?.username && <span className="muted">Signed in as {auth.username}</span>}
          <PathLink to={APP} className="button secondary small">
            <ArrowLeft size={15} aria-hidden="true" /> Back to the app
          </PathLink>
        </span>
      </header>

      <main className="admin-main">
        <h1>Admin console</h1>
        <div className="settings-tabs admin-tabs" role="tablist" aria-label="Admin console">
          {tabs.map(({ id, label, icon: Icon, count, quiet }) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`admin-tab-${id}`}
              aria-selected={tab === id}
              aria-controls="admin-panel"
              className={`settings-tab${tab === id ? ' active' : ''}`}
              onClick={() => setTab(id)}
            >
              <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
              {label}
              {count !== undefined && count > 0 && <span className={`admin-count${quiet ? ' quiet' : ''}`}>{count}</span>}
            </button>
          ))}
        </div>

        <section id="admin-panel" role="tabpanel" aria-labelledby={`admin-tab-${tab}`} className="admin-panel">
          {tab === 'accounts' && (
            <Loaded query={accounts} what="accounts">
              {(page) => <AccountsTab page={page} me={auth?.username ?? null} onPage={goTo('accounts')} />}
            </Loaded>
          )}
          {tab === 'invites' && (
            <Loaded query={invites} what="invite codes">
              {(page) => <InvitesTab page={page} onPage={goTo('invites')} />}
            </Loaded>
          )}
          {tab === 'early-access' && (
            <Loaded query={requests} what="early-access requests">
              {(page) => <EarlyAccessTab page={page} onPage={goTo('early-access')} />}
            </Loaded>
          )}
        </section>
      </main>
    </div>
  )
}

function Loaded<T>({
  query,
  what,
  children,
}: {
  query: { data?: T; error: unknown; isPending: boolean; refetch: () => unknown }
  what: string
  children: (data: T) => ReactNode
}) {
  if (query.data !== undefined) return children(query.data)
  if (query.isPending) return <p className="muted admin-status">Loading {what}…</p>
  return (
    <div className="admin-status">
      <p className="error">
        Could not load the {what}: {message(query.error)}
      </p>
      <button type="button" className="small secondary" onClick={() => void query.refetch()}>
        Try again
      </button>
    </div>
  )
}

/** After any change, every list may have moved (an invite used, a request invited): refetch them all. */
function useRefresh() {
  const client = useQueryClient()
  return () => client.invalidateQueries({ queryKey: adminKeys.all })
}

/** "1–50 of 120" with Previous / Next, under a paged table; nothing when it all fits on one page. */
function Pager({ page, onPage }: { page: Page<unknown>; onPage: (offset: number) => void }) {
  if (page.offset === 0 && !page.has_more) return null
  const first = page.items.length ? page.offset + 1 : page.offset
  return (
    <nav className="admin-pager" aria-label="Pages">
      <span className="muted">
        {formatCount(first)}–{formatCount(page.offset + page.items.length)} of {formatCount(page.total)}
      </span>
      <button
        type="button"
        className="small secondary"
        disabled={page.offset === 0}
        onClick={() => onPage(Math.max(0, page.offset - PAGE_SIZE))}
      >
        Previous
      </button>
      <button
        type="button"
        className="small secondary"
        disabled={!page.has_more}
        onClick={() => onPage(page.offset + PAGE_SIZE)}
      >
        Next
      </button>
    </nav>
  )
}

// --------------------------------------------------------------------------- accounts

function AccountsTab({
  page,
  me,
  onPage,
}: {
  page: Page<Account>
  me: string | null
  onPage: (offset: number) => void
}) {
  const [granting, setGranting] = useState<Account | null>(null)
  const [deleting, setDeleting] = useState<Account | null>(null)
  const accounts = page.items
  if (page.total === 0) return <p className="muted admin-status">No accounts yet.</p>
  return (
    <>
      <p className="admin-summary muted">
        {formatCount(page.total)} {page.total === 1 ? 'account' : 'accounts'}
      </p>
      <div className="admin-table-wrap card">
        <table className="admin-table">
          <thead>
            <tr>
              <th scope="col">Account</th>
              <th scope="col">Joined</th>
              <th scope="col">Last sign-in</th>
              <th scope="col">Tokens used</th>
              <th scope="col" className="num">
                Cost
              </th>
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((account) => (
              <tr key={account.id}>
                <th scope="row">
                  <span className="admin-user">{account.username}</span>
                  {account.is_admin && <span className="badge admin-badge">Admin</span>}
                  {!account.onboarded && <span className="badge">Setting up</span>}
                </th>
                <td>{day(account.created_at)}</td>
                <td>{day(account.last_seen_at)}</td>
                <td>
                  <TokenMeter used={account.tokens_used} granted={account.tokens_granted} />
                </td>
                <td className="num">{formatUsd(account.cost_usd)}</td>
                <td className="admin-actions">
                  <button type="button" className="small" onClick={() => setGranting(account)}>
                    Grant tokens
                  </button>
                  <button
                    type="button"
                    className="small secondary admin-icon-button"
                    disabled={account.username === me}
                    title={account.username === me ? "You can't delete your own account" : `Delete ${account.username}`}
                    aria-label={`Delete ${account.username}`}
                    onClick={() => setDeleting(account)}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={page} onPage={onPage} />
      {granting && <GrantDialog account={granting} onClose={() => setGranting(null)} />}
      {deleting && <DeleteDialog account={deleting} onClose={() => setDeleting(null)} />}
    </>
  )
}

function TokenMeter({ used, granted }: { used: number; granted: number }) {
  const share = granted > 0 ? Math.min(1, used / granted) : 1
  const out = used >= granted
  return (
    <div className={`admin-meter${out ? ' out' : ''}`}>
      <span className="admin-meter-figures">
        <strong>{formatCount(used)}</strong> <span className="muted">of {formatCount(granted)}</span>
        {out && <span className="admin-out">Used up</span>}
      </span>
      <span
        className="admin-meter-bar"
        role="meter"
        aria-label="Share of the granted tokens used"
        aria-valuemin={0}
        aria-valuemax={granted}
        aria-valuenow={Math.min(used, granted)}
      >
        <span style={{ width: `${share * 100}%` }} />
      </span>
    </div>
  )
}

function GrantDialog({ account, onClose }: { account: Account; onClose: () => void }) {
  const refresh = useRefresh()
  const [amount, setAmount] = useState('')
  const tokens = Number(amount)
  const valid = Number.isInteger(tokens) && tokens > 0
  const grant = useMutation({
    mutationFn: () => adminApi.grantTokens(account.id, tokens),
    onSuccess: async () => {
      await refresh()
      onClose()
    },
  })
  const left = Math.max(0, account.tokens_granted - account.tokens_used)
  return (
    <Modal title={`Grant tokens to ${account.username}`} onClose={onClose}>
      <form
        className="admin-form"
        onSubmit={(e: FormEvent) => {
          e.preventDefault()
          if (valid) grant.mutate()
        }}
      >
        <p>
          {formatCount(account.tokens_used)} of {formatCount(account.tokens_granted)} used, {formatCount(left)} left.
          Tokens never renew: this adds to what the account may use.
        </p>
        <TokenInput label="Tokens to add" value={amount} onChange={setAmount} autoFocus />
        {valid && (
          <p className="muted">
            New allowance: {formatCount(account.tokens_granted + tokens)} tokens ({formatCount(left + tokens)} left)
          </p>
        )}
        {grant.error && <p className="error">{message(grant.error)}</p>}
        <div className="admin-dialog-buttons">
          <button type="button" className="secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={!valid || grant.isPending}>
            {grant.isPending ? 'Granting…' : 'Grant'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

function DeleteDialog({ account, onClose }: { account: Account; onClose: () => void }) {
  const refresh = useRefresh()
  const [typed, setTyped] = useState('')
  const remove = useMutation({
    mutationFn: () => adminApi.deleteAccount(account.id),
    onSuccess: async () => {
      await refresh()
      onClose()
    },
  })
  return (
    <Modal title={`Delete ${account.username}?`} onClose={onClose}>
      <form
        className="admin-form"
        onSubmit={(e: FormEvent) => {
          e.preventDefault()
          if (typed.trim().toLowerCase() === account.username) remove.mutate()
        }}
      >
        <p>
          This deletes the account and everything in it: jobs, applications, CVs, work history and journal. It
          can&rsquo;t be undone.
        </p>
        <label className="admin-field">
          Type <strong>{account.username}</strong> to confirm
          <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoFocus />
        </label>
        {remove.error && <p className="error">{message(remove.error)}</p>}
        <div className="admin-dialog-buttons">
          <button type="button" className="secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            className="secondary admin-danger"
            disabled={typed.trim().toLowerCase() !== account.username || remove.isPending}
          >
            {remove.isPending ? 'Deleting…' : 'Delete account'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

// --------------------------------------------------------------------------- invite codes

function InvitesTab({ page, onPage }: { page: InvitePage; onPage: (offset: number) => void }) {
  const invites = page.items
  const refresh = useRefresh()
  const [allowance, setAllowance] = useState(String(DEFAULT_ALLOWANCE))
  const [count, setCount] = useState('1')
  const [note, setNote] = useState('')
  const [fresh, setFresh] = useState<number[]>([])
  const tokens = Number(allowance)
  const n = Number(count)
  const valid = Number.isInteger(tokens) && tokens >= 0 && allowance !== '' && Number.isInteger(n) && n >= 1 && n <= 50
  const create = useMutation({
    mutationFn: () => adminApi.createInvites({ token_allowance: tokens, count: n, note: note.trim() || null }),
    onSuccess: async (codes) => {
      setFresh(codes.map((c) => c.id))
      setNote('')
      onPage(0) // new codes are unused and newest: they lead the first page
      await refresh()
    },
  })
  const revoke = useMutation({ mutationFn: adminApi.revokeInvite, onSuccess: refresh })

  return (
    <>
      <form
        className="card admin-generate"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid) create.mutate()
        }}
      >
        <h2>Generate invite codes</h2>
        <p className="muted">
          Each code signs up one account, which starts with the tokens you set here. Tokens never renew: grant more
          from Accounts.
        </p>
        <div className="admin-generate-fields">
          <TokenInput label="Starting tokens" value={allowance} onChange={setAllowance} />
          <label className="admin-field admin-field-count">
            Codes
            <input
              type="number"
              min={1}
              max={50}
              step={1}
              value={count}
              onChange={(e) => setCount(e.target.value)}
              required
            />
          </label>
          <label className="admin-field admin-field-note">
            <span>
              Note <span className="muted">(optional)</span>
            </span>
            <input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={256}
              placeholder="Who it's for"
            />
          </label>
        </div>
        {create.error && <p className="error">{message(create.error)}</p>}
        <div>
          <button type="submit" disabled={!valid || create.isPending}>
            {create.isPending ? 'Generating…' : n > 1 ? `Generate ${n} codes` : 'Generate code'}
          </button>
        </div>
      </form>

      {revoke.error && <p className="error">{message(revoke.error)}</p>}
      {page.total === 0 ? (
        <p className="muted admin-status">No invite codes yet.</p>
      ) : (
        <div className="admin-table-wrap card">
          <table className="admin-table">
            <thead>
              <tr>
                <th scope="col">Code</th>
                <th scope="col" className="num">
                  Starting tokens
                </th>
                <th scope="col">Note</th>
                <th scope="col">Created</th>
                <th scope="col">Status</th>
                <th scope="col">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {invites.map((invite) => (
                <tr key={invite.id} className={fresh.includes(invite.id) ? 'admin-fresh' : undefined}>
                  <th scope="row">
                    <code className="admin-code">{invite.code}</code>
                  </th>
                  <td className="num">{formatCount(invite.token_allowance)}</td>
                  <td className="admin-note">{invite.note ?? <span className="muted">—</span>}</td>
                  <td>{day(invite.created_at)}</td>
                  <td>
                    {invite.used_at ? (
                      <span className="badge">
                        Used by {invite.used_by_username ?? 'a deleted account'} · {day(invite.used_at)}
                      </span>
                    ) : (
                      <span className="badge admin-unused">Unused</span>
                    )}
                  </td>
                  <td className="admin-actions">
                    {!invite.used_at && (
                      <>
                        <CopyButton text={signupLink(invite.code)} label="Copy link" />
                        <button
                          type="button"
                          className="small secondary admin-icon-button"
                          aria-label={`Revoke ${invite.code}`}
                          title="Revoke"
                          disabled={revoke.isPending}
                          onClick={() => revoke.mutate(invite.id)}
                        >
                          <Trash2 size={15} aria-hidden="true" />
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={page} onPage={onPage} />
    </>
  )
}

// --------------------------------------------------------------------------- early access

function EarlyAccessTab({ page, onPage }: { page: EarlyAccessPage; onPage: (offset: number) => void }) {
  const refresh = useRefresh()
  const [inviting, setInviting] = useState<EarlyAccessRequest | null>(null)
  const dismiss = useMutation({ mutationFn: adminApi.dismissEarlyAccess, onSuccess: refresh })
  const requests = page.items
  if (page.total === 0)
    return (
      <p className="muted admin-status">
        No early-access requests yet. People without an invite code can leave their e-mail on the sign-up page.
      </p>
    )
  return (
    <>
      {dismiss.error && <p className="error">{message(dismiss.error)}</p>}
      <div className="admin-table-wrap card">
        <table className="admin-table">
          <thead>
            <tr>
              <th scope="col">E-mail</th>
              <th scope="col">Requested</th>
              <th scope="col">Invite</th>
              <th scope="col">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {requests.map((request) => (
              <tr key={request.id}>
                <th scope="row" className="admin-email">
                  {request.email}
                </th>
                <td>{day(request.created_at)}</td>
                <td>
                  {request.invite ? (
                    <span className="admin-invited">
                      <code className="admin-code">{request.invite.code}</code>
                      <span className="badge">
                        {request.invite.used_at ? `Signed up as ${request.invite.used_by_username ?? '—'}` : 'Invited'}
                      </span>
                    </span>
                  ) : (
                    <span className="badge admin-unused">Waiting</span>
                  )}
                </td>
                <td className="admin-actions">
                  {request.invite ? (
                    !request.invite.used_at && <InviteMailLink email={request.email} code={request.invite.code} />
                  ) : (
                    <button type="button" className="small" onClick={() => setInviting(request)}>
                      Create invite
                    </button>
                  )}
                  <button
                    type="button"
                    className="small secondary admin-icon-button"
                    aria-label={`Dismiss ${request.email}`}
                    title="Dismiss"
                    disabled={dismiss.isPending}
                    onClick={() => dismiss.mutate(request.id)}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={page} onPage={onPage} />
      {inviting && <InviteRequestDialog request={inviting} onClose={() => setInviting(null)} />}
    </>
  )
}

function InviteRequestDialog({ request, onClose }: { request: EarlyAccessRequest; onClose: () => void }) {
  const refresh = useRefresh()
  const [allowance, setAllowance] = useState(String(DEFAULT_ALLOWANCE))
  const tokens = Number(allowance)
  const valid = allowance !== '' && Number.isInteger(tokens) && tokens >= 0
  const create = useMutation({
    mutationFn: () => adminApi.createInvites({ token_allowance: tokens, early_access_id: request.id }),
    onSuccess: refresh,
  })
  const code = create.data?.[0]?.code
  return (
    <Modal title={code ? 'Invite created' : `Invite ${request.email}`} onClose={onClose}>
      {code ? (
        <div className="admin-form">
          <p>Send this code, or the sign-up link with it filled in, to {request.email}:</p>
          <p className="admin-created-code">
            <code className="admin-code">{code}</code>
            <CopyButton text={code} label="Copy code" />
          </p>
          <div className="admin-dialog-buttons">
            <button type="button" className="secondary" onClick={onClose}>
              Done
            </button>
            <CopyButton text={signupLink(code)} label="Copy sign-up link" />
            <InviteMailLink email={request.email} code={code} primary />
          </div>
        </div>
      ) : (
        <form
          className="admin-form"
          onSubmit={(e) => {
            e.preventDefault()
            if (valid) create.mutate()
          }}
        >
          <p>A single-use code for {request.email}. Their account starts with these tokens.</p>
          <TokenInput label="Starting tokens" value={allowance} onChange={setAllowance} autoFocus />
          {create.error && <p className="error">{message(create.error)}</p>}
          <div className="admin-dialog-buttons">
            <button type="button" className="secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" disabled={!valid || create.isPending}>
              {create.isPending ? 'Creating…' : 'Create invite'}
            </button>
          </div>
        </form>
      )}
    </Modal>
  )
}

/** Opens the admin's mail app with the invite written out. */
function InviteMailLink({ email, code, primary = false }: { email: string; code: string; primary?: boolean }) {
  const body = `Hi,\n\nYour invite to Pica is ready. Sign up here:\n${signupLink(code)}\n\nOr enter the code ${code} on the sign-up page.\n`
  const href = `mailto:${email}?subject=${encodeURIComponent('Your Pica invite')}&body=${encodeURIComponent(body)}`
  return (
    <a className={`button small${primary ? ' primary' : ' secondary'}`} href={href}>
      <Mail size={14} aria-hidden="true" /> E-mail invite
    </a>
  )
}

// --------------------------------------------------------------------------- shared

function TokenInput({
  label,
  value,
  onChange,
  autoFocus = false,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  autoFocus?: boolean
}) {
  return (
    <div className="admin-field admin-tokens">
      <label>
        {label}
        <input
          type="number"
          inputMode="numeric"
          min={0}
          step={1000}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required
          autoFocus={autoFocus}
        />
      </label>
      <span className="admin-presets">
        {TOKEN_PRESETS.map((preset) => (
          <button
            key={preset}
            type="button"
            className={`small secondary${Number(value) === preset ? ' active' : ''}`}
            onClick={() => onChange(String(preset))}
          >
            {preset >= 1_000_000 ? `${preset / 1_000_000}M` : `${preset / 1000}k`}
          </button>
        ))}
      </span>
    </div>
  )
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => setCopied(false), 1600)
    return () => window.clearTimeout(timer)
  }, [copied])
  return (
    <button
      type="button"
      className="small secondary"
      onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true))}
    >
      {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}{' '}
      {copied ? 'Copied' : label}
    </button>
  )
}

function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      className="update-dialog admin-dialog"
      aria-labelledby="admin-dialog-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose()
      }}
    >
      <h2 id="admin-dialog-title">{title}</h2>
      {children}
    </dialog>
  )
}
