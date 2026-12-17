import { useQueryClient } from '@tanstack/react-query'
import { Archive, Download, RotateCcw, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import './import-export.css'
import { describeError } from '../cv/api.ts'
import { WORK_HISTORY_CHANGED, type WorkHistoryExport, workHistoryApi } from '../work-history/api.ts'
import { accountApi, type RestorePreview, type TableCounts } from './api.ts'

/** Saves `blob` as a file named `filename`. */
function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}

/** Saves `data` as an indented, human-readable JSON file. */
function downloadJson(data: unknown, filename: string) {
  downloadBlob(new Blob([JSON.stringify(data, null, 2) + '\n'], { type: 'application/json' }), filename)
}

/** Today as `YYYY-MM-DD` (local time), for file names. */
function today(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

const entries = (n: number) => (n === 1 ? '1 entry' : `${n} entries`)
const duplicates = (n: number) => (n === 1 ? '1 duplicate' : `${n} duplicates`)

/** A work-history file waiting for the user to choose between replacing and merging. */
type PendingImport = { items: WorkHistoryExport[]; existing: number }

type Status = { kind: 'ok' | 'error'; text: string } | null

/** The kinds of data the restore dialog compares, by archive table. */
const SUMMARY: [table: string, label: string][] = [
  ['work_history', 'Career entries'],
  ['work_journal_entries', 'Work journal notes'],
  ['applications', 'Applications'],
  ['generated_cvs', 'Generated CVs'],
  ['companies', 'Companies with tags or notes'],
]

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

export default function ImportExportPage() {
  return (
    <div className="ie-page">
      <AccountSection />
      <WorkHistorySection />
    </div>
  )
}

/** An archive checked by the server, waiting for the user to confirm the restore. */
type PendingRestore = { file: File; preview: RestorePreview }

/** The whole account as one ZIP archive: download it, or restore one (replacing everything). */
function AccountSection() {
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState<Status>(null)
  const [pending, setPending] = useState<PendingRestore | null>(null)

  const run = async (action: () => Promise<string>) => {
    setBusy(true)
    setStatus(null)
    try {
      setStatus({ kind: 'ok', text: await action() })
    } catch (e) {
      setStatus({ kind: 'error', text: describeError(e) })
    } finally {
      setBusy(false)
    }
  }

  const download = () =>
    run(async () => {
      const { blob, filename } = await accountApi.export()
      downloadBlob(blob, filename)
      return `Downloaded ${filename}.`
    })

  const check = (file: File) =>
    run(async () => {
      setPending({ file, preview: await accountApi.preview(file) })
      return ''
    })

  const restore = (file: File) =>
    run(async () => {
      const { restored } = await accountApi.restore(file)
      await queryClient.invalidateQueries()
      window.dispatchEvent(new Event(WORK_HISTORY_CHANGED))
      const career = plural(restored.work_history ?? 0, 'career entry', 'career entries')
      const applications = plural(restored.applications ?? 0, 'application', 'applications')
      return `Restored ${file.name}: ${career}, ${applications}.`
    })

  return (
    <section className="card ie-section">
      <div className="ie-section-text">
        <h2>All your data</h2>
        <p className="muted">
          Everything CareerVaultHQ keeps for you in one ZIP archive of plain JSON files: career, work journal,
          applications, generated CVs, company tags and notes, and settings.
        </p>
        <p className="ie-warning">Restoring an archive replaces all the data in this account.</p>
      </div>
      <div className="ie-actions">
        <button type="button" className="secondary" onClick={download} disabled={busy}>
          <Archive size={16} aria-hidden /> Download all
        </button>
        <button type="button" onClick={() => fileInput.current?.click()} disabled={busy}>
          <RotateCcw size={16} aria-hidden /> Restore…
        </button>
        <input
          ref={fileInput}
          type="file"
          accept=".zip,application/zip"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (file) void check(file)
          }}
        />
      </div>
      {status?.text && (
        <p className={`ie-status ${status.kind === 'error' ? 'error' : 'muted'}`} role="status">
          {status.text}
        </p>
      )}
      {pending && (
        <RestoreDialog
          file={pending.file}
          preview={pending.preview}
          busy={busy}
          onDownload={download}
          onRestore={() => {
            setPending(null)
            void restore(pending.file)
          }}
          onClose={() => setPending(null)}
        />
      )}
    </section>
  )
}

/** Confirms a restore: what the archive holds against what the account holds now. */
function RestoreDialog({
  file,
  preview,
  busy,
  onDownload,
  onRestore,
  onClose,
}: {
  file: File
  preview: RestorePreview
  busy: boolean
  onDownload: () => void
  onRestore: () => void
  onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  const count = (counts: TableCounts, table: string) => counts[table] ?? 0
  const exported = preview.exported_at ? new Date(preview.exported_at).toLocaleString() : null

  return (
    <dialog
      ref={ref}
      className="ie-dialog ie-restore"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose()
      }}
    >
      <h2>Replace all your data?</h2>
      <p className="muted">
        {file.name}
        {exported ? `, exported ${exported}` : ''}.
      </p>
      <table className="ie-compare">
        <thead>
          <tr>
            <th scope="col" />
            <th scope="col">Now</th>
            <th scope="col">After restoring</th>
          </tr>
        </thead>
        <tbody>
          {SUMMARY.map(([table, label]) => (
            <tr key={table}>
              <th scope="row">{label}</th>
              <td>{count(preview.current, table)}</td>
              <td>{count(preview.incoming, table)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="ie-warning">
        Everything now in this account is deleted and replaced by the archive. This cannot be undone. Your sign-in, LLM
        usage and the job feed stay as they are.
      </p>
      <p className="muted">
        Not sure?{' '}
        <button type="button" className="ie-link" onClick={onDownload} disabled={busy}>
          Download your current data
        </button>{' '}
        first.
      </p>
      <div className="ie-dialog-buttons">
        <button type="button" className="secondary" onClick={onClose} autoFocus>
          Cancel
        </button>
        <button type="button" className="ie-danger" onClick={onRestore} disabled={busy}>
          Replace everything
        </button>
      </div>
    </dialog>
  )
}

/** The work history alone, as the JSON array `GET /api/work-history/json` returns. */
function WorkHistorySection() {
  const fileInput = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState<Status>(null)
  const [pending, setPending] = useState<PendingImport | null>(null)

  const run = async (action: () => Promise<string>) => {
    setBusy(true)
    setStatus(null)
    try {
      setStatus({ kind: 'ok', text: await action() })
    } catch (e) {
      setStatus({ kind: 'error', text: describeError(e) })
    } finally {
      setBusy(false)
    }
  }

  const exportWorkHistory = () =>
    run(async () => {
      const items = await workHistoryApi.exportJson()
      downloadJson(items, `careervault-work-history-${today()}.json`)
      return `Exported ${entries(items.length)}.`
    })

  const importItems = (items: WorkHistoryExport[], replace: boolean) =>
    run(async () => {
      const created = await workHistoryApi.importJson(items, replace)
      const skipped = items.length - created.length
      const verb = replace ? 'Replaced the work history with' : 'Imported'
      return `${verb} ${entries(created.length)}${skipped > 0 ? ` (${duplicates(skipped)} skipped)` : ''}.`
    })

  const onFile = async (file: File) => {
    setStatus(null)
    let items: unknown
    try {
      items = JSON.parse(await file.text())
    } catch {
      setStatus({ kind: 'error', text: `${file.name} is not a valid JSON file.` })
      return
    }
    if (!Array.isArray(items)) {
      setStatus({ kind: 'error', text: 'Not a work history export: expected a JSON array of entries.' })
      return
    }
    if (items.length === 0) {
      setStatus({ kind: 'error', text: 'The file holds no work history entries.' })
      return
    }
    setBusy(true)
    let existing: number
    try {
      existing = (await workHistoryApi.list()).length
    } catch (e) {
      setStatus({ kind: 'error', text: describeError(e) })
      setBusy(false)
      return
    }
    setBusy(false)
    // The server validates each entry; a malformed one comes back as an error naming it.
    if (existing > 0) setPending({ items: items as WorkHistoryExport[], existing })
    else void importItems(items as WorkHistoryExport[], false)
  }

  return (
    <>
      <section className="card ie-section">
        <div className="ie-section-text">
          <h2>Work history</h2>
          <p className="muted">
            Positions, education and certificates as a JSON array. A file exported here can be imported again,
            here or on another installation.
          </p>
        </div>
        <div className="ie-actions">
          <button type="button" className="secondary" onClick={exportWorkHistory} disabled={busy}>
            <Download size={16} aria-hidden /> Export
          </button>
          <button type="button" onClick={() => fileInput.current?.click()} disabled={busy}>
            <Upload size={16} aria-hidden /> Import…
          </button>
          <input
            ref={fileInput}
            type="file"
            accept=".json,application/json"
            hidden
            onChange={(e) => {
              const file = e.target.files?.[0]
              e.target.value = ''
              if (file) void onFile(file)
            }}
          />
        </div>
        {status && (
          <p className={`ie-status ${status.kind === 'error' ? 'error' : 'muted'}`} role="status">
            {status.text}
          </p>
        )}
      </section>

      {pending && (
        <ReplaceOrMergeDialog
          incoming={pending.items.length}
          existing={pending.existing}
          onChoose={(replace) => {
            setPending(null)
            void importItems(pending.items, replace)
          }}
          onClose={() => setPending(null)}
        />
      )}
    </>
  )
}

/** Asks what to do with the work history already there before importing a file. */
function ReplaceOrMergeDialog({
  incoming,
  existing,
  onChoose,
  onClose,
}: {
  incoming: number
  existing: number
  onChoose: (replace: boolean) => void
  onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  return (
    <dialog
      ref={ref}
      className="ie-dialog"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose()
      }}
    >
      <h2>You already have a work history</h2>
      <p className="muted">
        It holds {entries(existing)}; the file has {entries(incoming)}. What should happen to the current ones?
      </p>
      <ul className="ie-choices">
        <li>
          <strong>Merge</strong> keeps them and adds the entries from the file, skipping the ones already there.
        </li>
        <li>
          <strong>Replace</strong> deletes them and keeps only the entries from the file.
        </li>
      </ul>
      <div className="ie-dialog-buttons">
        <button type="button" className="secondary" onClick={onClose}>
          Cancel
        </button>
        <button type="button" className="ie-danger" onClick={() => onChoose(true)}>
          Replace
        </button>
        <button type="button" onClick={() => onChoose(false)} autoFocus>
          Merge
        </button>
      </div>
    </dialog>
  )
}
