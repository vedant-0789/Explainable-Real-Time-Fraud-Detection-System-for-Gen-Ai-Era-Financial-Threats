import { useMemo } from 'react'
import { formatINR } from '../lib/format'

interface Node { id: string; type: string; label: string; fan_in?: number }
interface Edge { source: string; target: string; amount: number; risk_band: string; status: string }

/**
 * Mule-network view: the focus payee in the centre, the customers who paid it
 * on the left, other payees those customers also pay on the right.
 *
 * Hand-laid-out SVG rather than a force simulation, deliberately: a force graph
 * of 30 nodes jitters, never settles the same way twice, and an analyst cannot
 * describe what they saw. A fixed layout is comparable between cases.
 */
export function PayeeNetwork({
  focus, nodes, edges, fanIn,
}: { focus: string; nodes: Node[]; edges: Edge[]; fanIn: number }) {
  const layout = useMemo(() => {
    const customers = nodes.filter((n) => n.type === 'customer')
    const others = nodes.filter((n) => n.type === 'payee' && n.id !== focus)
    const H = Math.max(220, Math.max(customers.length, others.length) * 26 + 40)
    const pos = new Map<string, { x: number; y: number }>()
    pos.set(focus, { x: 310, y: H / 2 })
    customers.forEach((n, i) =>
      pos.set(n.id, { x: 70, y: 28 + ((i + 0.5) * (H - 56)) / Math.max(1, customers.length) }),
    )
    others.forEach((n, i) =>
      pos.set(n.id, { x: 550, y: 28 + ((i + 0.5) * (H - 56)) / Math.max(1, others.length) }),
    )
    return { pos, H, customers, others }
  }, [nodes, edges, focus])

  const stroke: Record<string, string> = {
    low: 'var(--_low)', medium: 'var(--_med)', high: 'var(--_high)', critical: 'var(--_crit)',
  }

  if (nodes.length <= 1) {
    return (
      <p className="text-xs text-ink-2">
        This payee has only this one payment against it, so there is no network to show. A single
        inbound payment is not evidence of a mule account.
      </p>
    )
  }

  return (
    <figure
      style={
        {
          '--_low': 'rgb(var(--risk-low))',
          '--_med': 'rgb(var(--risk-medium))',
          '--_high': 'rgb(var(--risk-high))',
          '--_crit': 'rgb(var(--risk-critical))',
        } as React.CSSProperties
      }
    >
      <svg
        viewBox={`0 0 660 ${layout.H}`}
        className="w-full"
        role="img"
        aria-label={`Payment network around payee ${focus}. ${fanIn} distinct customers paid it.`}
      >
        {edges.map((e, i) => {
          const a = layout.pos.get(e.source)
          const b = layout.pos.get(e.target)
          if (!a || !b) return null
          const mx = (a.x + b.x) / 2
          return (
            <path
              key={i}
              d={`M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}`}
              fill="none"
              stroke={stroke[e.risk_band] ?? 'rgb(var(--border))'}
              strokeWidth={e.target === focus ? 1.6 : 0.7}
              strokeOpacity={e.target === focus ? 0.85 : 0.3}
              strokeDasharray={e.status === 'blocked' || e.status === 'held' ? '3 2' : undefined}
            />
          )
        })}
        {nodes.map((n) => {
          const p = layout.pos.get(n.id)
          if (!p) return null
          const isFocus = n.id === focus
          const r = isFocus ? 9 : n.type === 'customer' ? 4.5 : 3.5
          return (
            <g key={n.id}>
              <circle
                cx={p.x}
                cy={p.y}
                r={r}
                fill={isFocus ? 'rgb(var(--risk-critical))' : 'rgb(var(--surface))'}
                stroke={isFocus ? 'rgb(var(--risk-critical))' : 'rgb(var(--ink-3))'}
                strokeWidth={1.2}
              />
              <text
                x={n.type === 'customer' ? p.x - 9 : p.x + (isFocus ? 14 : 8)}
                y={p.y + 3}
                textAnchor={n.type === 'customer' ? 'end' : 'start'}
                fontSize={isFocus ? 11 : 8.5}
                fill={isFocus ? 'rgb(var(--ink))' : 'rgb(var(--ink-3))'}
                fontFamily="ui-monospace, monospace"
              >
                {n.label}
                {isFocus ? ` ← fan-in ${fanIn}` : ''}
              </text>
            </g>
          )
        })}
      </svg>
      <figcaption className="mt-2 text-2xs text-ink-3">
        Left: customers who paid <span className="num">{focus}</span>. Right: other payees those
        same customers pay. Line colour is the payment's risk band; dashed lines were held or
        blocked. A high fan-in from unrelated customers over a short window is the classic mule
        signature — but on simulated data it is a demonstration of the view, not a detection.
        Total inbound value shown:{' '}
        <span className="num">
          {formatINR(edges.filter((e) => e.target === focus).reduce((a, e) => a + e.amount, 0))}
        </span>
        .
      </figcaption>
    </figure>
  )
}
