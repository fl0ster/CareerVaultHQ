import { type FormEvent, useState } from 'react'
import { type CandidateDetails, type CandidateDetailsInput, candidateDetailsApi, type LanguageEntry } from './api.ts'
import { EMPTY_LANGUAGE, toDetailsInput as toDraft } from './details.ts'
import PhotoPicker from './PhotoPicker.tsx'
import { setCandidateDetails, useCandidateDetails } from './store.ts'
import ErrorState from '../mascot/ErrorState.tsx'
import LoadingState from '../shell/LoadingState.tsx'

type Draft = CandidateDetailsInput

/** Which part of the details a My Profile tab edits. */
export type DetailsSection = 'details' | 'languages'

/** The fields each tab edits; saving keeps every other field as last loaded. */
const SECTION_FIELDS: Record<DetailsSection, (keyof Draft)[]> = {
  details: ['first_name', 'last_name', 'email', 'phone', 'website', 'github', 'linkedin', 'location', 'photo'],
  languages: ['languages'],
}

export default function CandidateDetailsForm({ section }: { section: DetailsSection }) {
  // `undefined` until loaded; shown from the cache straight away and reloaded on entry.
  const query = useCandidateDetails(true)
  const details = query.data
  const [draft, setDraft] = useState<Draft>(() => toDraft(details ?? null))
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // Fresh details (the first load, a reload in the background) replace the form's values
  // unless it holds edits of its own.
  const [base, setBase] = useState(details)
  if (details !== base) {
    setBase(details)
    if (JSON.stringify(draft) === JSON.stringify(toDraft(base ?? null))) setDraft(toDraft(details ?? null))
  }

  const apply = (d: CandidateDetails | null) => {
    setDraft(toDraft(d))
    setCandidateDetails(d)
  }

  const dirty = details !== undefined && JSON.stringify(draft) !== JSON.stringify(toDraft(details ?? null))

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((prev) => ({ ...prev, [key]: value }))

  const setLanguage = (index: number, patch: Partial<LanguageEntry>) =>
    set(
      'languages',
      draft.languages.map((l, i) => (i === index ? { ...l, ...patch } : l)),
    )

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setSaveError(null)
    try {
      // Only this tab's fields come from the form: the rest stay as last loaded, never stale.
      const ownFields = Object.fromEntries(SECTION_FIELDS[section].map((k) => [k, draft[k]]))
      apply(await candidateDetailsApi.save({ ...toDraft(details ?? null), ...ownFields }))
    } catch (err) {
      setSaveError(String(err instanceof Error ? err.message : err))
    } finally {
      setSaving(false)
    }
  }

  const reset = () => {
    if (details !== undefined) apply(details)
    setSaveError(null)
  }

  if (details === undefined) {
    if (query.error && !query.isFetching) {
      return (
        <ErrorState errors={`Could not load candidate details: ${query.error.message}`} onRetry={() => query.refetch()} />
      )
    }
    return <LoadingState variant="detail" />
  }

  return (
    <form className="cp-form cd-form" onSubmit={submit}>
      <h2>{section === 'details' ? 'Personal details' : 'Languages'}</h2>

      {section === 'details' && (
        <>
          {/* Who the candidate is: the picture beside the name, set apart from the contact details. */}
          <div className="cd-identity">
            <PhotoPicker photo={draft.photo} onChange={(photo) => set('photo', photo)} />
            <div className="cd-identity-names">
              <label>
                First name *
                <input required value={draft.first_name} onChange={(e) => set('first_name', e.target.value)} />
              </label>
              <label>
                Last name *
                <input required value={draft.last_name} onChange={(e) => set('last_name', e.target.value)} />
              </label>
            </div>
          </div>

          <div className="cd-grid">
            <label>
              Email
              <input type="email" value={draft.email} onChange={(e) => set('email', e.target.value)} />
            </label>
            <label>
              Phone
              <input value={draft.phone} onChange={(e) => set('phone', e.target.value)} />
            </label>
            <label>
              Website
              <input value={draft.website} onChange={(e) => set('website', e.target.value)} placeholder="example.com" />
            </label>
            <label>
              GitHub
              <input value={draft.github} onChange={(e) => set('github', e.target.value)} placeholder="github.com/you" />
            </label>
            <label>
              LinkedIn
              <input value={draft.linkedin} onChange={(e) => set('linkedin', e.target.value)} placeholder="linkedin.com/in/you" />
            </label>
            <label>
              Location
              <input value={draft.location} onChange={(e) => set('location', e.target.value)} />
            </label>
          </div>
        </>
      )}

      {section === 'languages' && (
        <fieldset className="cd-fieldset">
          <legend className="sr-only">Languages</legend>
          {draft.languages.length === 0 && <p className="cp-status">No languages yet.</p>}
          {draft.languages.map((entry, i) => (
            <div key={i} className="cd-row cd-row-inline">
              <label>
                Language
                <input value={entry.language} onChange={(e) => setLanguage(i, { language: e.target.value })} />
              </label>
              <label>
                Level
                <input value={entry.level} onChange={(e) => setLanguage(i, { level: e.target.value })} placeholder="Native / C1 / B2" />
              </label>
              <button
                type="button"
                className="secondary small danger"
                onClick={() => set('languages', draft.languages.filter((_, j) => j !== i))}
              >
                Remove
              </button>
            </div>
          ))}
          <button
            type="button"
            className="secondary small"
            onClick={() => set('languages', [...draft.languages, { ...EMPTY_LANGUAGE }])}
          >
            Add language
          </button>
        </fieldset>
      )}

      {saveError && <p className="error">{saveError}</p>}

      <div className="cp-actions">
        <button type="submit" disabled={saving || !dirty}>
          {saving ? 'Saving…' : 'Save details'}
        </button>
        <button type="button" className="secondary" onClick={reset} disabled={saving || !dirty}>
          Discard changes
        </button>
      </div>
    </form>
  )
}
