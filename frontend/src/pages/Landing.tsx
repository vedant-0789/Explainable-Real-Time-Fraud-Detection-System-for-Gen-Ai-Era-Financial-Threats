import { Link } from 'react-router-dom'
import { Card } from '../components/primitives'
import { api } from '../lib/api'
import { useAsync } from '../lib/hooks'
import { fixed, pct } from '../lib/format'

export function Landing() {
  const health = useAsync(() => api.health(), [])
  const res = useAsync(() => api.results(), [])

  const exp = (res.data?.['experiments'] ?? null) as
    | { aggregate?: Record<string, { pr_auc?: { mean: number } }> }
    | null
  const ours = exp?.aggregate?.['feature_fusion']?.pr_auc?.mean
  const payOnly = exp?.aggregate?.['xgb_payment']?.pr_auc?.mean

  return (
    <div className="mx-auto max-w-4xl space-y-8 py-4">
      <section>
        <h1 className="text-3xl leading-tight">
          In a scam payment, the victim presses send.
        </h1>
        <p className="mt-4 text-base leading-relaxed text-ink-2">
          Digital arrest. A fake bank officer. A cloned voice saying it is your son in hospital. The
          victim authorises the transfer themselves, from their own phone, with their own
          credentials. Everything a bank's fraud model looks at — the device, the session, the
          login — is genuine, because it <em>is</em> genuine.
        </p>
        <p className="mt-3 text-base leading-relaxed text-ink-2">
          The evidence was in the phone call that happened four minutes earlier. The handset heard
          it. The bank never will.
        </p>
      </section>

      <section className="grid gap-3 sm:grid-cols-3">
        <Card title="The phone knows">
          <p className="text-xs leading-relaxed text-ink-2">
            On-device detection of coercive conversation — authority impersonation, threats,
            secrecy, OTP requests. Already shipping on Android phones.
          </p>
        </Card>
        <Card title="The bank decides">
          <p className="text-xs leading-relaxed text-ink-2">
            Payment-side scam scoring from behaviour, velocity, payee history and device. Already
            deployed by card networks.
          </p>
        </Card>
        <Card title="They don't talk">
          <p className="text-xs leading-relaxed text-ink-2">
            Nobody has published what that broken link is worth. AegisX measures it — and the
            cheapest privacy-respecting way to close it.
          </p>
        </Card>
      </section>

      <section className="card p-5">
        <h2 className="text-lg">What crosses the boundary</h2>
        <p className="mt-2 text-sm text-ink-2">
          The transcript stays on the device. The bank receives four things and nothing else:
        </p>
        <pre className="num mt-3 overflow-x-auto rounded bg-surface-2 p-3 text-xs leading-relaxed">
{`{
  "score": 0.94,                  // one number, from a model you can audit
  "tactics": ["authority_impersonation",
              "threat_of_penalty", "secrecy"],
  "age_minutes": 4,               // how recently
  "count_72h": 3                  // how often
}`}
        </pre>
        <p className="mt-3 text-xs text-ink-3">
          The API endpoint that receives this has no transcript field, and the database has no
          column to store one. The schema is the privacy control, not a policy document.
        </p>
      </section>

      {ours !== undefined && payOnly !== undefined && (
        <section className="card p-5">
          <h2 className="text-lg">The headline result</h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            <div>
              <div className="label">Payment features only</div>
              <div className="num mt-1 text-2xl">{fixed(payOnly, 3)}</div>
              <div className="text-2xs text-ink-3">PR-AUC, 5 seeds</div>
            </div>
            <div>
              <div className="label">With conversation evidence</div>
              <div className="num mt-1 text-2xl text-risk-low">{fixed(ours, 3)}</div>
              <div className="text-2xs text-ink-3">PR-AUC, 5 seeds</div>
            </div>
            <div>
              <div className="label">Relative improvement</div>
              <div className="num mt-1 text-2xl">{pct(ours / payOnly - 1, 0)}</div>
              <div className="text-2xs text-ink-3">on simulated linkage</div>
            </div>
          </div>
          <p className="mt-3 text-xs text-ink-2">
            On simulated data, because no public dataset pairs scam conversations with the payments
            they cause. The simulator, its assumptions and its leakage tripwires are all in the
            repository — and the numbers above are read from <code>results/</code>, never
            hardcoded.{' '}
            <Link to="/research" className="text-accent underline">
              See the full results, limitations included
            </Link>
            .
          </p>
        </section>
      )}

      <section className="flex flex-wrap gap-2">
        <Link to="/simulator" className="btn-primary">
          Watch a scam get intercepted
        </Link>
        <Link to="/shield" className="btn-ghost">
          Try the on-device detector
        </Link>
        <Link to="/research" className="btn-ghost">
          Model &amp; research
        </Link>
        <Link to="/login" className="btn-ghost">
          Analyst console
        </Link>
      </section>

      <section className="rounded border border-border bg-surface-2 p-4 text-xs text-ink-2">
        <h2 className="mb-1 text-sm text-ink">What this is not</h2>
        <ul className="list-inside list-disc space-y-1">
          <li>It is not connected to any bank and does not protect real money.</li>
          <li>
            On-device scam-call detection is not new — Google ships it. Payment-side scam scoring is
            not new either — Mastercard ships it. The contribution here is the measured handoff
            between the two, and what it costs in privacy.
          </li>
          <li>
            Every payment, customer and conversation shown is simulated. The conversation risk
            scores are real outputs of a real model on real corpus text; the link between a
            conversation and a payment is not.
          </li>
        </ul>
        {health.data && (
          <p className="num mt-2 text-2xs text-ink-3">
            API {health.data.status} · env {health.data.env} ·{' '}
            {Object.entries(health.data.artifacts)
              .map(([k, v]) => `${k}:${v ? 'ok' : 'missing'}`)
              .join(' · ')}
          </p>
        )}
      </section>
    </div>
  )
}
