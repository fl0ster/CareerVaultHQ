import { type ChangeEvent, useRef, useState } from 'react'
import { ImageUp, Trash2, UserRound, X } from 'lucide-react'
import { toPhoto } from './details.ts'

/** The profile picture: with its Upload/Change and Remove buttons stacked beside it, or
 * (`compact`) on its own, changed by clicking it and removed with a small × in its corner.
 * `onChange` gets the new picture as a data URL (`''`: removed); while it runs (a save),
 * the controls wait. */
export default function PhotoPicker({
  photo,
  onChange,
  size = 96,
  compact = false,
}: {
  photo: string
  onChange: (photo: string) => void | Promise<void>
  size?: number
  compact?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const change = async (next: () => Promise<string> | string, failure: string) => {
    setBusy(true)
    setError(null)
    try {
      await onChange(await next())
    } catch (err) {
      setError(err instanceof Error && err.message ? `${failure}: ${err.message}` : failure)
    } finally {
      setBusy(false)
    }
  }

  const pick = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (file) void change(() => toPhoto(file), 'Could not use that image. Try a PNG, JPEG or WebP file')
  }

  const remove = () => void change(() => '', 'Could not remove the picture')
  const fileInput = (
    <input
      ref={input}
      type="file"
      accept="image/png,image/jpeg,image/webp"
      hidden
      onChange={pick}
      aria-label="Profile picture"
    />
  )

  if (compact) {
    return (
      <div className="photo-picker compact">
        <span className="photo-picker-avatar" style={{ width: size, height: size }}>
          <button
            type="button"
            className="photo-picker-preview"
            disabled={busy}
            onClick={() => input.current?.click()}
            aria-label={photo ? 'Change picture' : 'Upload picture'}
            title={photo ? 'Change picture' : 'Upload picture'}
          >
            {photo ? <img src={photo} alt="" /> : <UserRound size={Math.round(size * 0.42)} strokeWidth={1.5} />}
            <span className="photo-picker-hover" aria-hidden="true">
              <ImageUp size={Math.round(size * 0.3)} strokeWidth={1.9} />
            </span>
          </button>
          {photo && (
            <button
              type="button"
              className="photo-picker-remove"
              disabled={busy}
              onClick={remove}
              aria-label="Remove picture"
              title="Remove picture"
            >
              <X size={12} strokeWidth={2.6} />
            </button>
          )}
        </span>
        {fileInput}
        {error && <p className="error photo-picker-error">{error}</p>}
      </div>
    )
  }

  return (
    <div className="photo-picker">
      <span className="photo-picker-preview" style={{ width: size, height: size }} aria-hidden="true">
        {photo ? <img src={photo} alt="" /> : <UserRound size={Math.round(size * 0.42)} strokeWidth={1.5} />}
      </span>
      <div className="photo-picker-actions">
        <button type="button" className="secondary small" disabled={busy} onClick={() => input.current?.click()}>
          <ImageUp size={15} strokeWidth={1.9} aria-hidden="true" />
          {photo ? 'Change picture' : 'Upload picture'}
        </button>
        {photo && (
          <button
            type="button"
            className="secondary small danger"
            disabled={busy}
            onClick={remove}
          >
            <Trash2 size={15} strokeWidth={1.9} aria-hidden="true" />
            Remove
          </button>
        )}
        {fileInput}
      </div>
      {error && <p className="error photo-picker-error">{error}</p>}
    </div>
  )
}
