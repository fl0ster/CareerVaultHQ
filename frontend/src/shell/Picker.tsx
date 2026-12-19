import {
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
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

type PanelProps = {
  /** The panel, to open it, and for its content to close it once something is picked. */
  panel: RefObject<HTMLDivElement | null>
  /** What it opens from, and is placed by. */
  anchor: RefObject<HTMLElement | null>
  id?: string
  label: string
  /** Shown on top of the panel. */
  title?: string
  panelClass?: string
  onToggle: (open: boolean) => void
  onCancel: () => void
  onDone: () => void
  doneLabel?: string
  /** What is picked, left in the foot. */
  status?: ReactNode
  /** Something is picked that Done can apply. */
  ready?: boolean
  /** Picking something closes the panel, so there is no Done. */
  pickCloses?: boolean
  clearLabel?: string
  /** Offers to clear what is set. */
  onClear?: () => void
  /** Mounted while the panel is open. */
  children: ReactNode
}

/** The floating panel of a picker, with Cancel and Done in its foot. */
export function PickerPanel({
  panel,
  anchor,
  id,
  label,
  title,
  panelClass = '',
  onToggle,
  onCancel,
  onDone,
  doneLabel = 'Done',
  status,
  ready = true,
  pickCloses = false,
  clearLabel,
  onClear,
  children,
}: PanelProps) {
  const [open, setOpen] = useState(false)

  useLayoutEffect(() => {
    if (!open || !panel.current) return
    const follow = () => {
      if (panel.current && anchor.current) place(panel.current, anchor.current)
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
  }, [open, panel, anchor])

  // Focusable, so that a click between its controls leaves Escape working.
  return (
    <div
      ref={panel}
      id={id}
      popover="auto"
      className={`picker-panel ${panelClass}`}
      role="dialog"
      aria-label={label}
      tabIndex={-1}
      onToggle={(e) => {
        const opened = e.newState === 'open'
        setOpen(opened)
        onToggle(opened)
      }}
      data-no-open
    >
      {open && (
        <>
          {title && <h2 className="picker-title">{title}</h2>}
          {children}
          <div className="picker-foot">
            {status && <span role="status">{status}</span>}
            {onClear && (
              <button type="button" className="picker-quiet" onClick={onClear}>
                {clearLabel}
              </button>
            )}
            <button type="button" className="picker-action secondary" onClick={onCancel}>
              Cancel
            </button>
            {!pickCloses && (
              <button type="button" className="picker-action" onClick={onDone} disabled={!ready}>
                {doneLabel}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  )
}

type Props = Pick<
  PanelProps,
  'panel' | 'label' | 'status' | 'ready' | 'pickCloses' | 'clearLabel' | 'onClear' | 'children'
> & {
  icon: ReactNode
  /** What is set, as the text at rest. */
  text: string
  panelClass: string
  /** The panel opens: start from what is set. */
  onOpen: () => void
  /** The panel closed, other than by Cancel, Escape or clearing. */
  onApply: () => void
  disabled?: boolean
}

/** Underlined text which opens a floating panel to change it, with Cancel and Done. Cancel and
 * Escape leave it as it was. */
export default function Picker({
  panel,
  icon,
  text,
  label,
  onOpen,
  onApply,
  disabled = false,
  onClear,
  ...rest
}: Props) {
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const cancelled = useRef(false)

  const close = () => panel.current?.hidePopover()
  const cancel = () => {
    cancelled.current = true
    close()
  }

  const onToggle = (opened: boolean) => {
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
      <PickerPanel
        {...rest}
        panel={panel}
        anchor={trigger}
        id={id}
        label={label}
        onToggle={onToggle}
        onCancel={cancel}
        onDone={close}
        onClear={
          onClear &&
          (() => {
            cancel()
            onClear()
          })
        }
      />
    </span>
  )
}
