import type { ReactNode } from 'react'
import Magpie from './Magpie.tsx'

type Problem = string | null | undefined | false

type Props = {
  /** Every load error of the area, in any number: falsy entries are dropped, and with none left nothing renders. */
  errors: Problem | Problem[]
  /** Adds a "Try again" button under the messages; a click on the magpie retries too. */
  onRetry?: () => void
  /** A heading over the messages, for when the messages alone don't say what failed. */
  title?: string
  /**
   * `screen`: the whole app could not load. The animated `error` bird, large, in the middle of the viewport.
   * `page`: a page or detail has nothing to show. The animated `error` bird on its disc, like a page empty state.
   * `inline`: one part failed while the rest stays (a list that still shows its last rows, a dialog's body):
   * a still `error` bird (36px, cropped by its 28px disc) in front of the line.
   */
  variant?: 'screen' | 'page' | 'inline'
  /** More actions under the messages, such as the way back to a list. */
  children?: ReactNode
  className?: string
}

const BIRD = { screen: 120, page: 64, inline: 36 } as const

/** "Could not load the jobs: HTTP 503" reads as what failed, then (quieter) why. */
function Message({ text }: { text: string }) {
  const at = text.indexOf(': ')
  if (at < 0) return <span className="error-what">{text}</span>
  return (
    <>
      <span className="error-what">{text.slice(0, at)}.</span>{' '}
      <span className="error-why">{text.slice(at + 2)}</span>
    </>
  )
}

/**
 * Something failed to load: the stunned magpie keeps it company, on its rose `stage-danger` sky.
 * One per area, however many loads failed: they are listed together under the one bird.
 * With `onRetry` a "Try again" button sits under the messages, and the bird's stage retries too.
 */
export default function ErrorState({ errors, onRetry, title, variant = 'page', children, className = '' }: Props) {
  const messages = [...new Set((Array.isArray(errors) ? errors : [errors]).filter((e): e is string => !!e))]
  if (messages.length === 0) return null

  const stage = (
    <span className="error-stage" aria-hidden="true">
      <Magpie mood="error" still={variant === 'inline'} size={BIRD[variant]} />
    </span>
  )
  const retry = onRetry && (
    <button type="button" className="error-retry" onClick={onRetry}>
      Try again
    </button>
  )
  const several = messages.length > 1
  return (
    <div className={`error-state ${variant} ${className}`} role="alert">
      {onRetry ? (
        // The bird is part of the retry too; the labelled button under the messages is the one to tab to.
        <button type="button" className="error-stage-button" onClick={onRetry} tabIndex={-1} aria-hidden="true">
          {stage}
        </button>
      ) : (
        stage
      )}
      <div className="error-body">
        {title && <h2 className="error-title">{title}</h2>}
        {several ? (
          <>
            <p>A few things didn't load:</p>
            <ul>
              {messages.map((m) => (
                <li key={m}>
                  <Message text={m} />
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p>
            <Message text={messages[0]} />
          </p>
        )}
        {(retry || children) && (
          <div className="error-actions">
            {retry}
            {children}
          </div>
        )}
      </div>
    </div>
  )
}
