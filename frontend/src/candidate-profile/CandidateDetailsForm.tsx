import { type ChangeEvent, type FormEvent, useRef, useState } from 'react'
import { ImageUp, Trash2, UserRound } from 'lucide-react'
import { WORK_MODES } from '../applications/api.ts'
import {
  type CandidateDetails,
  type CandidateDetailsInput,
  candidateDetailsApi,
  DEFAULT_GROWTH_REACH,
  type LanguageEntry,
} from './api.ts'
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

const EMPTY_LANGUAGE: LanguageEntry = { language: '', level: '' }

function toDraft(details: CandidateDetails | null): Draft {
  return {
    first_name: details?.first_name ?? '',
    last_name: details?.last_name ?? '',
    email: details?.email ?? '',
    phone: details?.phone ?? '',
    website: details?.website ?? '',
    github: details?.github ?? '',
    linkedin: details?.linkedin ?? '',
    location: details?.location ?? '',
    country: details?.country ?? '',
    growth_reach: details?.growth_reach ?? DEFAULT_GROWTH_REACH,
    // Kept in the WORK_MODES order so a re-checked box does not make the draft look dirty.
    work_modes: WORK_MODES.map((m) => m.key).filter((m) => details?.work_modes.includes(m) ?? true),
    photo: details?.photo ?? '',
    languages: details?.languages.map((l) => ({ ...EMPTY_LANGUAGE, ...l })) ?? [],
  }
}

/** Longest side of the stored picture; the menu shows it at 40px, the form at 96px. */
const PHOTO_SIZE = 256

/** Reads an image file and returns it centre-cropped to a square and scaled down, as a JPEG data URL. */
async function toPhoto(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file)
  const side = Math.min(bitmap.width, bitmap.height)
  const size = Math.min(PHOTO_SIZE, side)
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Your browser cannot process images')
  ctx.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, size, size)
  bitmap.close()
  return canvas.toDataURL('image/jpeg', 0.88)
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString()
}

export default function CandidateDetailsForm({ section }: { section: DetailsSection }) {
  // `undefined` until loaded; shown from the cache straight away and reloaded on entry.
  const query = useCandidateDetails(true)
  const details = query.data
  const [draft, setDraft] = useState<Draft>(() => toDraft(details ?? null))
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [photoError, setPhotoError] = useState<string | null>(null)
  const photoInput = useRef<HTMLInputElement>(null)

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

  const pickPhoto = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setPhotoError(null)
    try {
      set('photo', await toPhoto(file))
    } catch {
      setPhotoError('Could not read that image. Try a PNG, JPEG or WebP file.')
    }
  }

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
      <p className="cp-status">
        Printed on every generated CV.{' '}
        {details ? `Last updated ${formatDate(details.updated_at)}.` : 'Not saved yet.'}
      </p>

      {section === 'details' && (
        <>
          <div className="cd-photo">
            <span className="cd-photo-preview" aria-hidden="true">
              {draft.photo ? <img src={draft.photo} alt="" /> : <UserRound size={40} strokeWidth={1.5} />}
            </span>
            <div className="cd-photo-body">
              <span className="cd-photo-label">Profile picture</span>
              <span className="cd-photo-hint">Shown in the menu and, if turned on in CV settings, on your CVs. Cropped to a square.</span>
              <div className="cd-photo-actions">
                <button type="button" className="secondary small" onClick={() => photoInput.current?.click()}>
                  <ImageUp size={15} strokeWidth={1.9} aria-hidden="true" />
                  {draft.photo ? 'Change picture' : 'Upload picture'}
                </button>
                {draft.photo && (
                  <button type="button" className="secondary small danger" onClick={() => set('photo', '')}>
                    <Trash2 size={15} strokeWidth={1.9} aria-hidden="true" />
                    Remove
                  </button>
                )}
              </div>
              <input
                ref={photoInput}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                hidden
                onChange={pickPhoto}
                aria-label="Profile picture"
              />
              {photoError && <p className="error">{photoError}</p>}
            </div>
          </div>

          <div className="cd-grid">
            <label>
              First name *
              <input required value={draft.first_name} onChange={(e) => set('first_name', e.target.value)} />
            </label>
            <label>
              Last name *
              <input required value={draft.last_name} onChange={(e) => set('last_name', e.target.value)} />
            </label>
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
