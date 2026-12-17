import { type ChangeEvent, useRef, useState } from 'react'
import { ImageUp, UserRound, X } from 'lucide-react'
import { toPhoto } from './details.ts'

/** The profile picture, changed by clicking it (an upload icon shows on hover) and removed
 * with a small × in its top right corner. `onChange` gets the new picture as a data URL (`''`: removed); while it runs (a save),
 * the controls wait. */
export default function PhotoPicker({
  photo,
  onChange,
  size = 96,
}: {
  photo: string
  onChange: (photo: string) => void | Promise<void>
  size?: number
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

  const inset = Math.round(size * (1 - Math.SQRT1_2) * 0.5 - 10)

  return (
    <div className="photo-picker">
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
            // on the circle's edge, at 45 degrees, whatever the size
            style={{ top: inset, right: inset }}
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
