import { type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { describeError } from '../cv/api.ts'
import './editableText.css'

type Props = {
  value: string
  /** What an emptied text goes back to. */
  fallback?: string
  label: string
  placeholder: string
  /** Enter leaves the text instead of starting a new line. */
  singleLine?: boolean
  disabled?: boolean
  autoFocus?: boolean
  className?: string
  /** How the text looks. Its line breaks have to be there as such or as blocks, as the edited text
   * is read back from the page. */
  children: (text: string) => ReactNode
  /** Stores the text; a rejection keeps it on screen, to be sent again. */
  onSave: (text: string) => Promise<unknown>
  /** Left empty, with no `fallback`: called instead of `onSave`. */
  onEmpty?: () => void
  /** Enter was pressed in a `singleLine` text. */
  onEnter?: () => void
}

/** The text as typed: without the breaks and spaces browsers add around it. */
function read(el: HTMLElement, singleLine: boolean): string {
  const text = el.innerText.replace(/\u00a0/g, ' ').replace(/\r\n?/g, '\n')
  return (singleLine ? text.replace(/\s+/g, ' ') : text.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n')).trim()
}

/** Text that is edited where it stands: a click puts the caret in it, leaving it saves and Escape
 * cancels. No field appears and nothing moves. */
export default function EditableText({
  value,
  fallback = '',
  label,
  placeholder,
  singleLine = false,
  disabled = false,
  autoFocus = false,
  className = '',
  children,
  onSave,
  onEmpty,
  onEnter,
}: Props) {
  const ref = useRef<HTMLSpanElement>(null)
  const before = useRef('')
  const cancelled = useRef(false)
  // The text being edited, as it was: the user changes its nodes under React, which therefore must
  // not render anything else into them, and starts over with new ones (`version`) afterwards.
  const [frozen, setFrozen] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  // Typed, but not stored (yet).
  const [unsaved, setUnsaved] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const pending = unsaved !== null && unsaved !== value
  const text = frozen ?? unsaved ?? value

  useEffect(() => {
    if (autoFocus) ref.current?.focus()
  }, [autoFocus])

  const start = () => {
    before.current = ref.current ? read(ref.current, singleLine) : ''
    cancelled.current = false
    setFrozen(text)
  }

  const leave = () => {
    const typed = ref.current && !cancelled.current ? read(ref.current, singleLine) : before.current
    setFrozen(null)
    setVersion((v) => v + 1)
    if (!typed && onEmpty) return onEmpty()
    const changed = typed !== before.current
    if (!changed && (!pending || cancelled.current)) return
    const next = (changed ? typed : text) || fallback
    setUnsaved(next)
    setError(null)
    onSave(changed ? typed : text)
      .then(() => setUnsaved((u) => (u === next ? null : u)))
      .catch((e) => setError(describeError(e)))
  }

  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.nativeEvent.isComposing) return
    if (e.key === 'Escape') {
      e.stopPropagation()
      cancelled.current = true
      e.currentTarget.blur()
    } else if (e.key === 'Enter' && singleLine) {
      e.preventDefault()
      e.currentTarget.blur()
      onEnter?.()
    }
  }

  return (
    <>
      <span
        key={version}
        ref={ref}
        className={`editable-text ${className}`}
        contentEditable={disabled && frozen === null ? false : 'plaintext-only'}
        suppressContentEditableWarning
        role="textbox"
        aria-multiline={!singleLine}
        aria-readonly={disabled}
        aria-label={label}
        data-placeholder={placeholder}
        onFocus={start}
        onBlur={leave}
        onKeyDown={onKeyDown}
        onInput={(e) => {
          // Browsers leave a line break in an emptied text, which would hide the placeholder.
          if (!e.currentTarget.textContent?.trim()) e.currentTarget.replaceChildren()
        }}
      >
        {text ? children(text) : null}
      </span>
      {error && pending && (
        <span className="error" role="alert">
          Not saved: {error}
        </span>
      )}
    </>
  )
}
