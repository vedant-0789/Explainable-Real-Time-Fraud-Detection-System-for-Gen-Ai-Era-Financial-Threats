import clsx from 'clsx'
import type { ReactNode } from 'react'

/** Risk and action are never communicated by colour alone: each carries a text
 *  label too, so the UI survives colour-blindness and greyscale. */

const RISK_STYLE: Record<string, string> = {
  low: 'text-risk-low ring-risk-low/30 bg-risk-low/10',
  medium: 'text-risk-medium ring-risk-medium/30 bg-risk-medium/10',
  high: 'text-risk-high ring-risk-high/30 bg-risk-high/10',
  critical: 'text-risk-critical ring-risk-critical/35 bg-risk-critical/10',
}

export function RiskPill({ band, score }: { band: string; score?: number }) {
  return (
    <span className={clsx('pill', RISK_STYLE[band] ?? RISK_STYLE.low)}>
      {band}
      {score !== undefined && <span className="num font-normal">{score.toFixed(3)}</span>}
    </span>
  )
}

const ACTION_STYLE: Record<string, string> = {
  approve: RISK_STYLE.low!,
  verify: RISK_STYLE.medium!,
  hold: RISK_STYLE.high!,
  block: RISK_STYLE.critical!,
}
export const ACTION_LABEL: Record<string, string> = {
  approve: 'Approve',
  verify: 'Verify',
  hold: 'Cooling-off hold',
  block: 'Block',
}

export function ActionPill({ action }: { action: string }) {
  return (
    <span className={clsx('pill', ACTION_STYLE[action] ?? ACTION_STYLE.approve)}>
      {ACTION_LABEL[action] ?? action}
    </span>
  )
}

export function SimulatedPill() {
  return (
    <span
      className="pill bg-surface-2 text-ink-3 ring-border"
      title="Created by the attack simulator. Not a real payment."
    >
      Simulated
    </span>
  )
}

export function Card({
  title,
  subtitle,
  right,
  children,
  className,
}: {
  title?: ReactNode
  subtitle?: ReactNode
  right?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={clsx('card p-4', className)}>
      {(title || right) && (
        <header className="mb-3 flex items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-base">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          {right}
        </header>
      )}
      {children}
    </section>
  )
}

export function Stat({
  label,
  value,
  hint,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
}) {
  return (
    <div className="card p-3">
      <div className="label">{label}</div>
      <div className="num mt-1 text-lg text-ink">{value}</div>
      {hint && <div className="mt-0.5 text-2xs text-ink-3">{hint}</div>}
    </div>
  )
}

/**
 * Every data surface must handle loading, empty and error. Making them required
 * arguments means a screen cannot ship with a blank flash or a bare spinner.
 * @see docs/DESIGN.md "Required states"
 */
export function Async<T>({
  state,
  empty,
  children,
  skeletonRows = 4,
  onRetry,
}: {
  state: { data: T | null; loading: boolean; error: string | null }
  empty: ReactNode
  children: (data: T) => ReactNode
  skeletonRows?: number
  onRetry?: () => void
}) {
  if (state.loading && state.data === null) {
    return (
      <div className="space-y-2" aria-busy="true" aria-live="polite">
        <span className="sr-only">Loading</span>
        {Array.from({ length: skeletonRows }).map((_, i) => (
          <div key={i} className="skel h-9 w-full" />
        ))}
      </div>
    )
  }
  if (state.error) {
    return (
      <div role="alert" className="rounded border border-risk-critical/30 bg-risk-critical/5 p-4">
        <p className="font-medium text-risk-critical">Could not load this</p>
        <p className="mt-1 text-xs text-ink-2">{state.error}</p>
        {onRetry && (
          <button type="button" className="btn-ghost mt-3" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    )
  }
  const d = state.data
  const isEmpty = d === null || (Array.isArray(d) && d.length === 0)
  if (isEmpty) {
    return <div className="rounded border border-dashed border-border p-6 text-center text-xs text-ink-2">{empty}</div>
  }
  return <>{children(d as T)}</>
}

export function Meter({ value, band }: { value: number; band: string }) {
  const pctw = Math.max(1, Math.min(100, value * 100))
  const bar: Record<string, string> = {
    low: 'bg-risk-low',
    medium: 'bg-risk-medium',
    high: 'bg-risk-high',
    critical: 'bg-risk-critical',
  }
  return (
    <div
      className="h-1.5 w-full overflow-hidden rounded-full bg-surface-2"
      role="meter"
      aria-valuenow={Number(value.toFixed(3))}
      aria-valuemin={0}
      aria-valuemax={1}
      aria-label="Risk score"
    >
      <div
        className={clsx('h-full rounded-full transition-all duration-panel', bar[band] ?? bar.low)}
        style={{ width: `${pctw}%` }}
      />
    </div>
  )
}
