import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { useAsync, useReducedMotion, useReveal } from '../lib/hooks'
import { pct } from '../lib/format'
import { useEffect, useRef, useState } from 'react'

/**
 * The one marketing surface in the project.
 *
 * Everything else here is an operational screen and is built for density and
 * scanning. This page has a different job -- someone arrives knowing nothing
 * and has to understand the problem in about twenty seconds -- so it is the
 * only place that spends room on scale, motion and a light source.
 *
 * The content is unchanged from the plainer version it replaces, including
 * every caveat. Looking better is not a licence to claim more.
 */

/** Counts up to a value when revealed. Static for reduced-motion readers. */
function CountUp({ to, decimals = 3, suffix = '' }: {
  to: number; decimals?: number; suffix?: string
}) {
  const reduced = useReducedMotion()
  const [v, setV] = useState(reduced ? to : 0)
  const ref = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    if (reduced) { setV(to); return }
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') { setV(to); return }

    let raf = 0
    const io = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return
      io.disconnect()
      const start = performance.now()
      const dur = 900
      const tick = (now: number) => {
        const t = Math.min(1, (now - start) / dur)
        // Same easing curve as the reveal, so the number and the card it sits
        // in settle together instead of racing.
        const eased = 1 - Math.pow(1 - t, 3)
        setV(to * eased)
        if (t < 1) raf = requestAnimationFrame(tick)
      }
      raf = requestAnimationFrame(tick)
    }, { threshold: 0.4 })

    io.observe(el)
    return () => { io.disconnect(); cancelAnimationFrame(raf) }
  }, [to, reduced])

  return <span ref={ref} className="num tabular-nums">{v.toFixed(decimals)}{suffix}</span>
}

export function Landing() {
  const health = useAsync(() => api.health(), [])
  const res = useAsync(() => api.results(), [])
  const root = useReveal([res.data])

  const exp = (res.data?.['experiments'] ?? null) as
    | { aggregate?: Record<string, { pr_auc?: { mean: number } }> }
    | null
  const ours = exp?.aggregate?.['feature_fusion']?.pr_auc?.mean
  const payOnly = exp?.aggregate?.['xgb_payment']?.pr_auc?.mean

  const para = (res.data?.['paraphrase_robustness'] ?? null) as
    | { evasion_rate?: number } | null

  return (
    <div ref={root}>
      {/* ---------------------------------------------------------- hero */}
      <section className="glow relative overflow-hidden">
        <div className="mx-auto max-w-[1100px] px-6 pb-20 pt-20 sm:pt-28">
          <p className="reveal label text-accent" data-reveal-index="0">
            Cross-channel scam interception · research prototype
          </p>

          <h1
            className="reveal mt-5 max-w-[16ch] text-4xl font-semibold text-ink sm:text-5xl lg:text-6xl"
            data-reveal-index="1"
          >
            In a scam payment, the victim presses send.
          </h1>

          <p
            className="reveal mt-7 max-w-[62ch] text-base leading-relaxed text-ink-2 sm:text-lg"
            data-reveal-index="2"
          >
            Digital arrest. A fake bank officer. A cloned voice saying it is your son in
            hospital. The victim authorises the transfer themselves, from their own phone,
            with their own credentials. Everything a bank's fraud model looks at — the
            device, the session, the login — is genuine, because it <em>is</em> genuine.
          </p>

          <p
            className="reveal mt-5 max-w-[62ch] text-base leading-relaxed text-ink sm:text-lg"
            data-reveal-index="3"
          >
            The evidence was in the phone call four minutes earlier. The handset heard it.
            <span className="text-ink-2"> The bank never will.</span>
          </p>

          <div className="reveal mt-10 flex flex-wrap gap-3" data-reveal-index="4">
            <Link to="/simulator" className="btn-primary lift px-5 py-2.5 text-sm">
              Watch a scam get intercepted
            </Link>
            <Link to="/research" className="btn-ghost lift px-5 py-2.5 text-sm">
              Model &amp; research
            </Link>
          </div>
        </div>
        <div className="rule-fade" />
      </section>

      {/* ------------------------------------------------- three channels */}
      <section className="mx-auto max-w-[1100px] px-6 py-16 sm:py-20">
        <h2 className="reveal max-w-[22ch] text-2xl font-semibold sm:text-3xl">
          Two systems already exist. Nobody connected them.
        </h2>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {([
            ['01', 'The phone knows',
             'On-device detection of coercive conversation — authority impersonation, threats, secrecy, OTP requests. Already shipping on Android phones.'],
            ['02', 'The bank decides',
             'Payment-side scam scoring from behaviour, velocity, payee history and device. Already deployed by card networks.'],
            ['03', "They don't talk",
             'Nobody has published what that broken link is worth. AegisX measures it — and the cheapest privacy-respecting way to close it.'],
          ] as const).map(([n, title, body], i) => (
            <article
              key={n}
              className="reveal lift card p-6 shadow-e1"
              data-reveal-index={i}
            >
              <div className="num text-2xs text-accent">{n}</div>
              <h3 className="mt-3 text-base font-semibold">{title}</h3>
              <p className="mt-2 text-xs leading-relaxed text-ink-2">{body}</p>
            </article>
          ))}
        </div>
      </section>

      {/* -------------------------------------------------- the envelope */}
      <section className="border-y border-border bg-surface-2/60">
        <div className="mx-auto grid max-w-[1100px] gap-10 px-6 py-16 sm:py-20 lg:grid-cols-[0.9fr_1.1fr] lg:items-center">
          <div>
            <h2 className="reveal text-2xl font-semibold sm:text-3xl">
              What crosses the boundary
            </h2>
            <p className="reveal mt-4 max-w-[48ch] text-sm leading-relaxed text-ink-2">
              The transcript stays on the device. The bank receives four things and nothing
              else.
            </p>
            <p className="reveal mt-4 max-w-[48ch] text-xs leading-relaxed text-ink-3">
              The API endpoint that receives this has no transcript field, and the database
              has no column to store one. The schema is the privacy control, not a policy
              document.
            </p>
          </div>

          <pre className="reveal num overflow-x-auto rounded-card bg-surface p-5 text-xs leading-relaxed shadow-e2 ring-1 ring-border">
{`{
  "score": 0.94,                  `}<span className="text-ink-3">{`// one number, from a model you can audit`}</span>{`
  "tactics": ["authority_impersonation",
              "threat_of_penalty", "secrecy"],
  "age_minutes": 4,               `}<span className="text-ink-3">{`// how recently`}</span>{`
  "count_72h": 3                  `}<span className="text-ink-3">{`// how often`}</span>{`
}`}
          </pre>
        </div>
      </section>

      {/* ---------------------------------------------------- the result */}
      {ours !== undefined && payOnly !== undefined && (
        <section className="mx-auto max-w-[1100px] px-6 py-16 sm:py-20">
          <h2 className="reveal text-2xl font-semibold sm:text-3xl">The headline result</h2>

          <div className="mt-10 grid gap-5 sm:grid-cols-3">
            <div className="reveal card p-6 shadow-e1" data-reveal-index="0">
              <div className="label">Payment features only</div>
              <div className="mt-2 text-4xl font-semibold text-ink-2">
                <CountUp to={payOnly} />
              </div>
              <div className="mt-1 text-2xs text-ink-3">PR-AUC, 5 seeds</div>
            </div>
            <div className="reveal card p-6 shadow-e2 ring-accent/30" data-reveal-index="1">
              <div className="label text-accent">With conversation evidence</div>
              <div className="mt-2 text-4xl font-semibold text-risk-low">
                <CountUp to={ours} />
              </div>
              <div className="mt-1 text-2xs text-ink-3">PR-AUC, 5 seeds</div>
            </div>
            <div className="reveal card p-6 shadow-e1" data-reveal-index="2">
              <div className="label">Relative improvement</div>
              <div className="mt-2 text-4xl font-semibold">
                <CountUp to={(ours / payOnly - 1) * 100} decimals={0} suffix="%" />
              </div>
              <div className="mt-1 text-2xs text-ink-3">on simulated linkage</div>
            </div>
          </div>

          <p className="reveal mt-6 max-w-[72ch] text-xs leading-relaxed text-ink-2">
            On simulated data, because no public dataset pairs scam conversations with the
            payments they cause. The simulator, its assumptions and its leakage tripwires are
            all in the repository — and the numbers above are read from <code>results/</code>,
            never hardcoded.{' '}
            <Link to="/research" className="text-accent underline underline-offset-2">
              See the full results, limitations included
            </Link>
            .
          </p>

          {para?.evasion_rate !== undefined && (
            <div className="reveal mt-8 rounded-card border border-risk-critical/40 bg-risk-critical/5 p-5">
              <h3 className="text-sm font-semibold text-ink">
                And the result that does not flatter us
              </h3>
              <p className="mt-2 max-w-[72ch] text-xs leading-relaxed text-ink-2">
                Reword a scam message by hand, keeping the coercive intent, and the detector
                misses{' '}
                <strong className="text-risk-critical">
                  {pct(para.evasion_rate, 0)}
                </strong>{' '}
                of the messages it had caught. The tactic rules fail with it. We put this on
                the front page because a panel will find it anyway, and because it is the
                reason the system falls back to the payment signal instead of trusting the
                conversation.
              </p>
            </div>
          )}
        </section>
      )}

      {/* ------------------------------------------------------- explore */}
      <section className="border-t border-border">
        <div className="mx-auto max-w-[1100px] px-6 py-16">
          <h2 className="reveal text-2xl font-semibold">See it work</h2>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {([
              ['/simulator', 'Attack simulator', 'Replay a scam turn by turn and watch the score move.'],
              ['/shield', 'Call shield', 'Score your own text on-device, in under a millisecond.'],
              ['/phone', 'Phone view', 'The warning as the customer sees it, in their language.'],
              ['/login', 'Analyst console', 'The bank side: queue, cases, explanations.'],
            ] as const).map(([to, title, body], i) => (
              <Link
                key={to}
                to={to}
                className="reveal lift card group p-5 shadow-e1"
                data-reveal-index={i}
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold">{title}</h3>
                  <span
                    aria-hidden
                    className="text-ink-3 transition-transform duration-panel ease-out group-hover:translate-x-0.5"
                  >
                    →
                  </span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-ink-2">{body}</p>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* -------------------------------------------------- what it isn't */}
      <section className="border-t border-border bg-surface-2/60">
        <div className="mx-auto max-w-[1100px] px-6 py-14">
          <h2 className="reveal text-sm font-semibold text-ink">What this is not</h2>
          <ul className="reveal mt-3 max-w-[76ch] space-y-2 text-xs leading-relaxed text-ink-2">
            <li>It is not connected to any bank and does not protect real money.</li>
            <li>
              On-device scam-call detection is not new — Google ships it. Payment-side scam
              scoring is not new either — Mastercard ships it. The contribution here is the
              measured handoff between the two, and what it costs in privacy.
            </li>
            <li>
              Every payment, customer and conversation shown is simulated. The conversation
              risk scores are real outputs of a real model on real corpus text; the link
              between a conversation and a payment is not.
            </li>
          </ul>
          {health.data && (
            <p className="num mt-4 text-2xs text-ink-3">
              API {health.data.status} · env {health.data.env} ·{' '}
              {Object.entries(health.data.artifacts)
                .map(([k, v]) => `${k}:${v ? 'ok' : 'missing'}`)
                .join(' · ')}
            </p>
          )}
        </div>
      </section>
    </div>
  )
}
