import { useEffect, useRef, useState } from 'react'
import { FileText, TriangleAlert } from 'lucide-react'
import { useLlm } from '../llm/store.ts'
import { type CvImportResult, isPdf, parseCv } from '../work-history/cvImport.ts'

type Props = {
  /** The CV read earlier in this wizard, when the user comes back to this step. */
  result: CvImportResult | null
  /** Move on, with the CV's data or (skipped) without. */
  onNext: (result: CvImportResult | null) => void
}

type Reading = { file: string; cancelled: boolean }

/** Step 2: drop a CV (PDF) to fill in the next steps, or skip it and type them in. */
export default function CvStep({ result: initial, onNext }: Props) {
  const llm = useLlm()
  const [result, setResult] = useState<CvImportResult | null>(initial)
  const [reading, setReading] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const run = useRef<Reading | null>(null)

  // Leaving the step stops the polling (the worker still finishes the job).
  useEffect(
    () => () => {
      if (run.current) run.current.cancelled = true
    },
    [],
  )

  const read = async (file: File) => {
    if (!isPdf(file)) {
      setError('That is not a PDF. Export your CV as a PDF and drop it again.')
      return
    }
    if (!llm.available) return // the notice below says why
    const current: Reading = { file: file.name, cancelled: false }
    run.current = current
    setReading(file.name)
    setError(null)
    try {
      const parsed = await parseCv(file, () => current.cancelled)
      if (current.cancelled) return
      setResult(parsed)
    } catch (err) {
      if (current.cancelled) return
      const reason = (err instanceof Error ? err.message : String(err)).replace(/\.$/, '')
      setError(`Could not read the CV: ${reason}.`)
    } finally {
      if (run.current === current) {
        run.current = null
        setReading(null)
      }
    }
  }

  const cancel = () => {
    if (run.current) run.current.cancelled = true
    run.current = null
    setReading(null)
  }

  const pick = () => !reading && input.current?.click()
  const found = result && summary(result)

  return (
    <div className="auth-card wizard-card">
      <header>
        <h1>Drop in your CV</h1>
        <p className="auth-note">
          Pica reads your name, contacts and work history from it, and you check them in the next steps. Nothing is saved
          until you do.
        </p>
      </header>

      <div
        className={`wizard-drop${over ? ' over' : ''}${reading ? ' busy' : ''}${result ? ' done' : ''}`}
        role="button"
        tabIndex={0}
        aria-disabled={!!reading}
        aria-describedby="wizard-drop-hint"
        onClick={pick}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' && e.key !== ' ') return
          e.preventDefault()
          pick()
        }}
        onDragOver={(e) => {
          e.preventDefault()
          if (!reading) setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          const file = e.dataTransfer.files[0]
          if (file && !reading) void read(file)
        }}
      >
        {reading ? (
          <strong role="status">
            <span className="spinner" aria-hidden="true" /> Reading {reading}…
          </strong>
        ) : result ? (
          <strong>
            <FileText size={18} aria-hidden="true" /> {found}
          </strong>
        ) : (
          <strong>
            <FileText size={18} aria-hidden="true" /> Drop your CV here
          </strong>
        )}
        <span id="wizard-drop-hint">
          {reading ? (
            'This takes up to a minute.'
          ) : (
            <>
              {result ? 'Drop another PDF to read it instead, or ' : 'A PDF, up to 10 pages. Or '}
              <span className="wizard-drop-link">pick one from disk</span>.
            </>
          )}
        </span>
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          hidden
          onChange={(ev) => {
            const file = ev.target.files?.[0]
            ev.target.value = ''
            if (file) void read(file)
          }}
        />
      </div>

      {(error || !llm.available) && (
        <p className="error" role="alert">
          {error ?? `Reading a CV needs AI features. ${llm.message}.`} You can skip this step and type your details in.
        </p>
      )}
      {result && result.warnings.length > 0 && !reading && (
        <ul className="wizard-warnings">
          {result.warnings.map((w) => (
            <li key={w}>
              <TriangleAlert size={14} aria-hidden="true" /> {w}
            </li>
          ))}
        </ul>
      )}

      <div className="wizard-actions">
        {reading ? (
          <button type="button" className="secondary" onClick={cancel}>
            Stop reading
          </button>
        ) : (
          <button type="button" className="auth-link" onClick={() => onNext(null)}>
            Skip, I&apos;ll type it in
          </button>
        )}
        <button type="button" className="primary" disabled={!result || !!reading} onClick={() => onNext(result)}>
          Continue
        </button>
      </div>
    </div>
  )
}

/** "Found your details and 4 positions", from what the CV gave. */
function summary(cv: CvImportResult): string {
  const d = cv.candidate_details
  const named = d.first_name.trim() !== '' || d.last_name.trim() !== ''
  const n = cv.work_history.length
  const entries = n === 1 ? '1 career entry' : `${n} career entries`
  if (named && n) return `Found your details and ${entries}`
  if (named) return 'Found your details'
  if (n) return `Found ${entries}`
  return 'Read it, but found little to use'
}
