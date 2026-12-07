import { useEffect, useRef, useState } from 'react'
import { Check, Copy, ExternalLink } from 'lucide-react'
import { closeUpdate, loadUpdates, type UpdateInfo, useUpdates } from './store.ts'
import './updates.css'

const STEPS: { label: string; command: string }[] = [
  { label: 'In the folder with your docker-compose.yml, download the new images', command: 'docker compose pull' },
  { label: 'Restart on them (your data in the volume is kept)', command: 'docker compose up -d' },
  { label: 'Optionally, free the space of the old images', command: 'docker image prune -f' },
]

/**
 * "New version available": how to update a self-hosted install. Opened from the ribbon on the
 * dashboard card; the check itself runs on the server (`/api/version`), never on the managed service.
 */
export default function UpdateDialog() {
  const { info, open } = useUpdates()
  useEffect(() => {
    void loadUpdates()
  }, [])
  if (!open || !info) return null
  return <UpdatePopup info={info} />
}

function UpdatePopup({ info }: { info: UpdateInfo }) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  return (
    <dialog
      ref={ref}
      className="update-dialog"
      aria-labelledby="update-title"
      onClose={closeUpdate}
      onClick={(e) => {
        if (e.target === ref.current) closeUpdate()
      }}
    >
      <h2 id="update-title">A new version is available</h2>
      <p className="update-versions">
        You run <strong>{info.current}</strong>; the latest is <strong>{info.latest}</strong>.
        {info.release_url && (
          <>
            {' '}
            <a href={info.release_url} target="_blank" rel="noreferrer">
              What’s new <ExternalLink size={13} strokeWidth={2} aria-hidden="true" />
            </a>
          </>
        )}
      </p>
      <ol className="update-steps">
        {STEPS.map((step) => (
          <li key={step.command}>
            <span>{step.label}:</span>
            <CommandLine command={step.command} />
          </li>
        ))}
      </ol>
      <p className="update-note muted">
        Database changes are applied on start. If <code>IMAGE=</code> in your <code>.env</code> pins a version, raise it
        first. Turn this notice off with <code>UPDATE_CHECK=false</code>.
      </p>
      <div className="update-buttons">
        <button type="button" className="primary" autoFocus onClick={closeUpdate}>
          Got it
        </button>
      </div>
    </dialog>
  )
}

function CommandLine({ command }: { command: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <span className="update-command">
      <code>{command}</code>
      <button
        type="button"
        className="icon-button"
        aria-label={copied ? 'Copied' : `Copy “${command}”`}
        title={copied ? 'Copied' : 'Copy'}
        onClick={() => {
          void navigator.clipboard?.writeText(command).then(() => {
            setCopied(true)
            window.setTimeout(() => setCopied(false), 1500)
          })
        }}
      >
        {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
      </button>
    </span>
  )
}
