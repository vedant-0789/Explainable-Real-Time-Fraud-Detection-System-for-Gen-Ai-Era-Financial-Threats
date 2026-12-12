import clsx from 'clsx'
import type { Explanation } from '../lib/api'
import { fixed } from '../lib/format'

/**
 * SHAP contributions as a waterfall, with the two CHANNELS visually separated.
 *
 * The channel split is the point of the whole project: an analyst needs to see
 * at a glance whether this decision came from the payment or from the
 * conversation. A single ranked bar chart hides exactly that.
 */
export function ShapWaterfall({ explanation }: { explanation?: Explanation | null }) {
  if (!explanation || !explanation.channel_totals) {
    return (
      <p className="text-xs leading-relaxed text-ink-2">
        No SHAP explanation was stored for this payment.
      </p>
    )
  }

  const rows = explanation.contributions ?? []
  const max = Math.max(...rows.map((r) => Math.abs(r.shap)), 0.0001)
  const totals = explanation.channel_totals

  return (
    <div>
      <div className="mb-3 grid grid-cols-2 gap-2 text-xs">
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Payment channel</div>
          <div className="num mt-0.5 text-sm">{totals.payment >= 0 ? '+' : ''}{fixed(totals.payment, 2)}</div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Conversation channel</div>
          <div className="num mt-0.5 text-sm">{totals.conversation >= 0 ? '+' : ''}{fixed(totals.conversation, 2)}</div>
        </div>
      </div>

      <table className="w-full text-xs">
        <caption className="sr-only">
          Feature contributions to the risk score, in log-odds. Positive values raise risk.
        </caption>
        <thead>
          <tr>
            <th scope="col" className="pb-1">Feature</th>
            <th scope="col" className="pb-1 text-right">Value</th>
            <th scope="col" className="pb-1 text-right">Effect</th>
            <th scope="col" className="w-[38%] pb-1">Contribution</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const w = (Math.abs(r.shap) / max) * 100
            const up = r.shap > 0
            return (
              <tr key={r.feature} className="border-t border-border/60">
                <td className="py-1.5 pr-2">
                  <span className="text-ink">{r.label}</span>
                  <span
                    className={clsx(
                      'ml-1.5 align-middle text-2xs uppercase tracking-wide',
                      r.channel === 'conversation' ? 'text-accent' : 'text-ink-3',
                    )}
                  >
                    {r.channel === 'conversation' ? 'conv' : 'pay'}
                  </span>
                </td>
                <td className="num py-1.5 text-right text-ink-2">{fixed(r.value, 2)}</td>
                <td className="num py-1.5 pr-2 text-right">
                  <span className={up ? 'text-risk-critical' : 'text-risk-low'}>
                    {up ? '+' : ''}{fixed(r.shap, 2)}
                  </span>
                </td>
                <td className="py-1.5">
                  <div className="relative h-3 w-full bg-surface-2">
                    <span className="absolute left-1/2 top-0 h-full w-px bg-border" />
                    <div
                      className={clsx('absolute top-0 h-full', up ? 'bg-risk-critical/70' : 'bg-risk-low/70')}
                      style={up ? { left: '50%', width: `${w / 2}%` } : { right: '50%', width: `${w / 2}%` }}
                    />
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-2 text-2xs text-ink-3">
        Values are SHAP contributions in log-odds against a base of{' '}
        <span className="num">{fixed(explanation.base_value, 2)}</span>. Bars right of centre raise
        risk; bars left lower it. "lowers" does not mean the feature is safe — only that it pushed
        this particular score down.
      </p>
    </div>
  )
}
