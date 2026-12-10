import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ActionPill, Async, Card, RiskPill } from '../components/primitives'
import { api } from '../lib/api'
import type { CaseRow } from '../lib/api'
import { formatINR, relativeTime } from '../lib/format'
import { useAsync, usePoll } from '../lib/hooks'
import { TACTIC_LABELS } from '../detector/tactics'

/** Ordered by money at risk, not by score.
 *
 *  An analyst with a finite queue should see the ₹4,20,000 hold before the
 *  ₹900 one even if the small one scores slightly higher. Sorting an alert
 *  queue by probability optimises the wrong quantity. */
export function Queue() {
  const [state, setState] = useState('open')
  const cases = useAsync(() => api.cases(state || undefined), [state])
  usePoll(() => cases.reload(), 8000)

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl">Alert queue</h1>
        <p className="text-xs text-ink-2">
          Cases are opened automatically whenever the policy chooses anything other than approve.
          Ordered by value at risk.
        </p>
      </div>

      <Card
        right={
          <div className="flex gap-1">
            {['open', 'escalated', 'closed', ''].map((s) => (
              <button
                key={s || 'all'}
                type="button"
                onClick={() => setState(s)}
                className={
                  state === s
                    ? 'btn-ghost bg-surface-2 px-2 py-1 text-xs'
                    : 'btn-ghost px-2 py-1 text-xs'
                }
              >
                {s || 'all'}
              </button>
            ))}
          </div>
        }
      >
        <Async
          state={cases}
          onRetry={cases.reload}
          skeletonRows={6}
          empty={
            state === 'open' ? (
              <>
                Nothing in the queue — the policy has approved everything so far. Try the{' '}
                <Link to="/simulator" className="text-accent underline">
                  attack simulator
                </Link>
                .
              </>
            ) : (
              `No ${state || ''} cases.`
            )
          }
        >
          {(rows: CaseRow[]) => (
            <ul className="divide-y divide-border">
              {[...rows]
                .sort((a, b) => b.amount - a.amount)
                .map((c) => (
                  <li key={c.case_id} className="flex flex-wrap items-center gap-3 py-2.5">
                    <div className="min-w-[8rem]">
                      <div className="num text-sm">{formatINR(c.amount)}</div>
                      <div className="text-2xs text-ink-3">{relativeTime(c.created_at)}</div>
                    </div>
                    <div className="min-w-[7rem]">
                      <div className="num text-xs text-ink-2">{c.customer_id}</div>
                      <div className="text-2xs text-ink-3">{c.state}</div>
                    </div>
                    <RiskPill band={c.risk_band} score={c.risk_score} />
                    <ActionPill action={c.action} />
                    <div className="flex flex-wrap gap-1">
                      {c.tactics.length === 0 ? (
                        <span className="text-2xs text-ink-3">no conversation evidence</span>
                      ) : (
                        c.tactics.map((t) => (
                          <span
                            key={t}
                            className="pill bg-surface-2 text-ink-2 ring-border"
                            title={TACTIC_LABELS[t] ?? t}
                          >
                            {t.replace(/_/g, ' ')}
                          </span>
                        ))
                      )}
                    </div>
                    <Link
                      to={`/case/${c.payment_id}`}
                      className="btn-ghost ml-auto px-2 py-1 text-xs"
                    >
                      Investigate
                    </Link>
                  </li>
                ))}
            </ul>
          )}
        </Async>
      </Card>
    </div>
  )
}
