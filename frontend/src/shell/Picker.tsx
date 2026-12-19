import {
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  type ToggleEvent,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import './picker.css'

/** Puts the panel under the text, or over it where there is no room, always inside the window.
 * By hand, as Safari 26 stretches a popover placed by CSS anchors to the window's height. */
function place(panel: HTMLElement, text: HTMLElement) {
  const at = text.getBoundingClientRect()
  const { clientWidth, clientHeight } = document.documentElement
  const { offsetWidth, offsetHeight } = panel
  const gap = 6
  const edge = 8
  const below = at.bottom + gap
  const top = below + offsetHeight <= clientHeight - edge ? below : at.top - gap - offsetHeight
  panel.style.left = `${Math.max(edge, Math.min(at.left, clientWidth - offsetWidth - edge))}px`
  panel.style.top = `${Math.max(edge, Math.min(top, clientHeight - offsetHeight - edge))}px`
}

type Props = {
  /** The panel, for its content to close it once something is picked. */
  panel: RefObject<HTMLDivElement | null>
  icon: ReactNode
  /** What is set, as the text at rest. */
  text: string
  label: string
  panelClass: string
  /** The panel opens: start from what is set. */
  onOpen: () => void
  /** The panel closed, other than by Cancel, Escape or clearing. */
  onApply: () => void
  /** What is picked, left in the foot. */
  status?: ReactNode
  /** Something is picked that Done can apply. */
  ready?: boolean
  /** Picking something closes the panel, so there is no Done. */
  pickCloses?: boolean
  disabled?: boolean
  clearLabel?: string
  /** Offers to clear what is set. */
  onClear?: () => void
  /** Mounted while the panel is open. */
  children: ReactNode
}

/** Underlined text which opens a floating panel to change it, with Cancel and Done. Cancel and
 * Escape leave it as it was. */
export default function Picker({
  panel,
  icon,
  text,
  label,
  panelClass,
  onOpen,
  onApply,
  status,
  ready = true,
  pickCloses = false,
  disabled = false,
  clearLabel,
  onClear,
  children,
}: Props) {
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const cancelled = useRef(false)
  const [open, setOpen] = useState(false)

  const close = () => panel.current?.hidePopover()
  const cancel = () => {
    cancelled.current = true
    close()
  }

  const onToggle = (e: ToggleEvent<HTMLDivElement>) => {
    const opened = e.newState === 'open'
    setOpen(opened)
    if (opened) {
      cancelled.current = false
      onOpen()
    } else if (!cancelled.current) {
      onApply()
    }
  }

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') cancelled.current = true
  }

  useLayoutEffect(() => {
    if (!open || !panel.current) return
    const follow = () => {
      if (panel.current && trigger.current) place(panel.current, trigger.current)
    }
    // At once, and as what is picked changes its size.
    const observer = new ResizeObserver(follow)
    observer.observe(panel.current)
    window.addEventListener('scroll', follow, true)
    window.addEventListener('resize', follow)
    return () => {
      observer.disconnect()
      window.removeEventListener('scroll', follow, true)
      window.removeEventListener('resize', follow)
    }
  }, [open, panel])

  return (
    <span className="picker" onKeyDown={onKeyDown}>
      <button
        ref={trigger}
        type="button"
        className="picker-trigger"
        popoverTarget={id}
        disabled={disabled}
        aria-haspopup="dialog"
        aria-label={`${label}: ${text}`}
      >
        {icon}
        <span>{text}</span>
      </button>
      {/* Focusable, so that a click between its controls leaves Escape working. */}
      <div
        ref={panel}
        id={id}
        popover="auto"
        className={`picker-panel ${panelClass}`}
        role="dialog"
        aria-label={label}
        tabIndex={-1}
        onToggle={onToggle}
        data-no-open
      >
        {open && (
          <>
            {children}
            <div className="picker-foot">
              {status && <span role="status">{status}</span>}
              {onClear && (
                <button
                  type="button"
                  className="picker-quiet"
                  onClick={() => {
                    cancel()
                    onClear()
                  }}
                >
                  {clearLabel}
                </button>
              )}
              <button type="button" className="picker-action secondary" onClick={cancel}>
                Cancel
              </button>
              {!pickCloses && (
                <button type="button" className="picker-action" onClick={close} disabled={!ready}>
                  Done
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </span>
  )
}
