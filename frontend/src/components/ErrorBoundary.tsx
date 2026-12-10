import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'

/**
 * A demo must not go to a blank screen in front of a panel.
 *
 * Written after exactly that happened: the simulator read `decision.status`,
 * a field that endpoint does not return, and one undefined property took the
 * whole app down. TypeScript cannot catch that, because types describe what we
 * BELIEVE crosses the network, not what actually does.
 *
 * So the boundary is the structural answer: a broken screen stays broken on its
 * own, the rest of the app keeps working, and the error is shown rather than
 * swallowed — a demo that hides its failures is worth less than one that admits
 * them.
 */
interface State {
  error: Error | null
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  override state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    // eslint-disable-next-line no-console
    console.error('AegisX screen crashed:', error, info.componentStack)
  }

  override render(): ReactNode {
    const { error } = this.state
    if (!error) return this.props.children
    return (
      <div
        role="alert"
        className="mx-auto max-w-xl rounded border border-risk-critical/30 bg-risk-critical/5 p-5"
      >
        <h2 className="text-base text-risk-critical">This screen failed to render</h2>
        <p className="mt-2 text-xs leading-relaxed text-ink-2">
          The rest of the application is unaffected — use the navigation above to continue. The
          error is shown here rather than hidden, because a prototype that conceals its failures
          cannot be trusted about its successes.
        </p>
        <pre className="num mt-3 overflow-x-auto rounded bg-surface-2 p-2 text-2xs text-ink-2">
          {error.message}
        </pre>
        <div className="mt-3 flex gap-2">
          <button
            type="button"
            className="btn-ghost text-xs"
            onClick={() => this.setState({ error: null })}
          >
            Try this screen again
          </button>
          <button
            type="button"
            className="btn-ghost text-xs"
            onClick={() => window.location.assign('/')}
          >
            Go to the start
          </button>
        </div>
      </div>
    )
  }
}
