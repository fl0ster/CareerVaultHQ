import { Component, type ReactNode } from 'react'

type Props = {
  children: ReactNode
  /** Shown in place of the children once they throw while rendering; `reset` renders them again. */
  fallback: (error: unknown, reset: () => void) => ReactNode
  /** A change (such as navigating elsewhere) clears a caught crash and renders the children again. */
  resetKey?: unknown
}

/** Catches a crash while rendering its children, so one broken view doesn't blank the screen. */
export default class ErrorBoundary extends Component<Props, { error: unknown; failed: boolean }> {
  state = { error: null as unknown, failed: false }

  static getDerivedStateFromError(error: unknown) {
    return { error, failed: true }
  }

  reset = () => this.setState({ error: null, failed: false })

  componentDidUpdate(prev: Props) {
    if (this.state.failed && prev.resetKey !== this.props.resetKey) this.reset()
  }

  render() {
    return this.state.failed ? this.props.fallback(this.state.error, this.reset) : this.props.children
  }
}
