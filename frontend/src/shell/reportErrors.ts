/**
 * The managed service's browser error reports: uncaught errors and unhandled promise rejections
 * are sent to `POST /api/client-errors`, which logs them for the operator (Sentry, CloudWatch).
 * There is no tracking script: only the error, its stack and the page (`#/jobs`, no query string).
 * Each distinct error is sent once, and at most a few per page load.
 */

const MAX_REPORTS = 5
let installed = false

function page(): string {
  return (window.location.hash.split('?')[0] || '#/').slice(0, 200)
}

export function reportErrors(): void {
  if (installed) return
  installed = true
  const sent = new Set<string>()

  const send = (message: string, stack?: string) => {
    const key = `${message}\n${stack ?? ''}`.slice(0, 1000)
    if (sent.size >= MAX_REPORTS || sent.has(key)) return
    sent.add(key)
    const body = JSON.stringify({
      message: message.slice(0, 4000) || '(no message)',
      stack: stack?.slice(0, 8000) || null,
      page: page(),
    })
    fetch('/api/client-errors', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body,
      keepalive: true,
    }).catch(() => {
      /* reporting must never cause more errors */
    })
  }

  window.addEventListener('error', (event) => {
    // Scripts of browser extensions and other origins are not ours to report.
    if (event.filename && !event.filename.startsWith(window.location.origin)) return
    send(event.message || String(event.error), event.error instanceof Error ? event.error.stack : undefined)
  })
  window.addEventListener('unhandledrejection', (event) => {
    const reason: unknown = event.reason
    if (reason instanceof Error) send(`Unhandled rejection: ${reason.message}`, reason.stack)
    else send(`Unhandled rejection: ${String(reason)}`)
  })
}
