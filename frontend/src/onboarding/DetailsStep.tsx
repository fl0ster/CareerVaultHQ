import { type FormEvent, useState } from 'react'
import { type CandidateDetailsInput, candidateDetailsApi } from '../candidate-profile/api.ts'
import { candidateDetailsStore } from '../candidate-profile/store.ts'

type Field = 'first_name' | 'last_name' | 'email' | 'phone' | 'location' | 'linkedin'

/** `max` matches the backend's limits (app/schemas/candidate_details.py). */
const FIELDS: {
  key: Field
  label: string
  max: number
  required?: boolean
  type?: string
  autoComplete: string
  wide?: boolean
}[] = [
  { key: 'first_name', label: 'First name', max: 128, required: true, autoComplete: 'given-name' },
  { key: 'last_name', label: 'Last name', max: 128, required: true, autoComplete: 'family-name' },
  { key: 'email', label: 'E-mail', max: 256, required: true, type: 'email', autoComplete: 'email', wide: true },
  { key: 'phone', label: 'Phone', max: 64, type: 'tel', autoComplete: 'tel' },
  { key: 'location', label: 'Location', max: 256, autoComplete: 'address-level2' },
  // Plain text: a CV often writes the profile without https://, which a url field refuses.
  { key: 'linkedin', label: 'LinkedIn', max: 512, autoComplete: 'url', wide: true },
]

type Props = {
  /** The saved details, with the CV's values in their blank fields. */
  initial: CandidateDetailsInput
  /** Fields whose value came from the CV, marked so the user knows to check them. */
  fromCv: ReadonlySet<string>
  /** Back to the CV step, keeping what was typed. */
  onBack: (draft: CandidateDetailsInput) => void
  /** Saved: move on (the wizard keeps the draft for when the user comes back). */
  onNext: (saved: CandidateDetailsInput) => void
}

/** Step 3: the personal details printed on every CV. Name, surname and e-mail are required. */
export default function DetailsStep({ initial, fromCv, onBack, onNext }: Props) {
  const [draft, setDraft] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const blank = FIELDS.find((f) => f.required && draft[f.key].trim() === '')
    if (blank) {
      setError(`${blank.label} can't be blank.`)
      return
    }
    setBusy(true)
    setError(null)
    try {
      const saved = await candidateDetailsApi.save(draft)
      candidateDetailsStore.set(saved)
      onNext(draft)
    } catch (err) {
      setError(`Could not save your details: ${err instanceof Error ? err.message : String(err)}`)
      setBusy(false)
    }
  }

  return (
    <form className="auth-card wizard-card" onSubmit={submit}>
      <header>
        <h1>Your details</h1>
        <p className="auth-note">
          {fromCv.size > 0
            ? 'Filled in from your CV: check them over and fix anything it got wrong.'
            : 'They go on the CVs Pica writes for you. You can add more in Settings later.'}
        </p>
      </header>
      <div className="wizard-grid">
        {FIELDS.map((f) => (
          <label key={f.key} className={f.wide ? 'wide' : undefined}>
            <span className="wizard-label">
              {f.label}
              {f.required && (
                <span className="wizard-required" aria-hidden="true">
                  *
                </span>
              )}
              {fromCv.has(f.key) && draft[f.key] === initial[f.key] && <span className="wizard-from-cv">from your CV</span>}
            </span>
            <input
              type={f.type ?? 'text'}
              autoComplete={f.autoComplete}
              value={draft[f.key]}
              onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
              required={f.required}
              maxLength={f.max}
            />
          </label>
        ))}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="wizard-actions">
        <button type="button" className="secondary" onClick={() => onBack(draft)} disabled={busy}>
          Back
        </button>
        <button type="submit" disabled={busy}>
          {busy ? 'Saving…' : 'Continue'}
        </button>
      </div>
    </form>
  )
}
