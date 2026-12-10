import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ActionPill, Async, Card, Meter, SimulatedPill, Stat,
} from '../components/primitives'
import { api } from '../lib/api'
import type { PaymentRow } from '../lib/api'
import { formatINR, formatINRCompact, relativeTime } from '../lib/format'
import { useAsync, usePoll } from '../lib/hooks'

export function Console() {
  const [band, setBand] = useState('')
  const [action, setAction] = useState('')
  const summary = useAsync(() => api.summary(), [])
  const payments = useAsync(() => api.payments({ limit: 60, band, action }), [band, action])
  const drift = useAsync(() => api.drift(), [])

  // Live stream by polling. A websocket would be nicer but polling is honest
  // about what it is and needs no extra infrastructure to justify.
  usePoll(() => {
    payments.reload()
    summary.reload()
  }, 6000)

  const d = drift.data as { available?: boolean; psi?: number; verdict?: string } | null

  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between gap-3">
        <div>
          <h1 className="text-xl">Analyst console</h1>
          <p className="text-xs text-ink-2">Live payment stream, refreshing every 6 seconds.</p>
        </div>
        <Link to="/queue" className="btn-ghost text-xs">
          Alert queue →
        </Link>
      </div>

      <Async state={summary} empty="No payments scored yet." skeletonRows={1}>
        {(s) => (
          <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
            <Stat label="Payments scored" value={s.payments_total.toLocaleString('en-IN')} />
            <Stat label="Open cases" value={s.open_cases} hint={`${s.escalated_cases} escalated`} />
            <Stat label="Value withheld" value={formatINRCompact(s.value_withheld_inr)} hint="held or blocked" />
            <Stat
              label="Held / blocked"
              value={(s.by_action['hold'] ?? 0) + (s.by_action['block'] ?? 0)}
              hint={`${s.by_action['verify'] ?? 0} step-up`}
            />
            <Stat
              label="Conversations"
              value={s.conversations_total.toLocaleString('en-IN')}
              hint={`${s.conversations_high_risk} scored ≥ 0.5`}
            />
            <Stat
              label="Score drift (PSI)"
              value={d?.available ? d.psi?.toFixed(3) : '—'}
              hint={d?.available ? d.verdict : 'needs ≥200 payments'}
            />
          </div>
        )}
      </Async>

      <Card
        title="Payment stream"
        subtitle="Scored at authorisation time, before the money moves."
        right={
          <div className="flex gap-2">
            <label className="sr-only" htmlFor="f-band">
              Filter by risk band
            </label>
            <select
              id="f-band"
              value={band}
              onChange={(e) => setBand(e.target.value)}
              className="rounded border border-border-strong bg-canvas px-2 py-1 text-xs"
            >
              <option value="">All risk bands</option>
              {['low', 'medium', 'high', 'critical'].map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
            <label className="sr-only" htmlFor="f-action">
              Filter by action
            </label>
            <select
              id="f-action"
              value={action}
              onChange={(e) => setAction(e.target.value)}
              className="rounded border border-border-strong bg-canvas px-2 py-1 text-xs"
            >
              <option value="">All actions</option>
              {['approve', 'verify', 'hold', 'block'].map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </div>
        }
      >
        <Async
          state={payments}
          onRetry={payments.reload}
          skeletonRows={8}
          empty={
            band || action ? (
              <>
                No payments match this filter.{' '}
                <button
                  type="button"
                  className="text-accent underline"
                  onClick={() => {
                    setBand('')
                    setAction('')
                  }}
                >
                  Clear filters
                </button>
              </>
            ) : (
              <>
                No payments yet. Run the{' '}
                <Link to="/simulator" className="text-accent underline">
                  attack simulator
                </Link>{' '}
                or make a payment from the{' '}
                <Link to="/phone" className="text-accent underline">
                  phone view
                </Link>
                .
              </>
            )
          }
        >
          {(rows: PaymentRow[]) => (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <caption className="sr-only">Recent payments with risk score and action</caption>
                <thead>
                  <tr>
                    <th scope="col" className="pb-2">When</th>
                    <th scope="col" className="pb-2">Customer</th>
                    <th scope="col" className="pb-2 text-right">Amount</th>
                    <th scope="col" className="pb-2">Payee</th>
                    <th scope="col" className="pb-2 w-28">Risk</th>
                    <th scope="col" className="pb-2">Action</th>
                    <th scope="col" className="pb-2">Status</th>
                    <th scope="col" className="pb-2" />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((p) => (
                    <tr key={p.id} className="border-t border-border/60 hover:bg-surface-2/60">
                      <td className="py-1.5 whitespace-nowrap text-ink-2">
                        {relativeTime(p.created_at)}
                      </td>
                      <td className="num py-1.5">{p.customer_id}</td>
                      <td className="num py-1.5 text-right">{formatINR(p.amount)}</td>
                      <td className="py-1.5">
                        <span className="num text-ink-2">{p.payee_id}</span>
                        {/* An empty label means we have never seen this payee
                            before, which is informative. Rendering it as
                            "Unknown payee" read like a data error instead. */}
                        <span className="ml-1 text-ink-3">{p.payee_label || 'New payee'}</span>
                      </td>
                      <td className="py-1.5">
                        <div className="flex items-center gap-2">
                          <span className="num w-10">{p.risk_score.toFixed(3)}</span>
                          <Meter value={p.risk_score} band={p.risk_band} />
                        </div>
                      </td>
                      <td className="py-1.5">
                        <ActionPill action={p.action} />
                      </td>
                      <td className="py-1.5">
                        <span className="text-ink-2">{p.status.replace(/_/g, ' ')}</span>
                        {p.is_simulated && (
                          <span className="ml-1">
                            <SimulatedPill />
                          </span>
                        )}
                      </td>
                      <td className="py-1.5 text-right">
                        <Link to={`/case/${p.id}`} className="text-accent underline">
                          Investigate
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Async>
      </Card>
    </div>
  )
}
