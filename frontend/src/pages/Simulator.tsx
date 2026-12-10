import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ACTION_LABEL, ActionPill, Async, Card, Meter, RiskPill } from '../components/primitives'
import { ShapWaterfall } from '../components/ShapWaterfall'
import { TACTIC_LABELS, tagTactics } from '../detector/tactics'
import { api } from '../lib/api'
import type { AttackResult } from '../lib/api'
import { fixed, formatINR } from '../lib/format'
import { useAsync, useReducedMotion } from '../lib/hooks'

/**
 * The demo centrepiece: run a scam end to end and watch the decision form.
 *
 * `benign_control` is deliberately on this list. A demo that can only show the
 * system firing proves nothing — a judge should be able to pick the harmless
 * scenario and watch it sail through on approve.
 */
export function Simulator() {
  const scenarios = useAsync(() => api.scenarios(), [])
  const [result, setResult] = useState<AttackResult | null>(null)
  const [running, setRunning] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [shown, setShown] = useState(0)
  const reduced = useReducedMotion()
  const timer = useRef<number>()

  useEffect(() => () => window.clearTimeout(timer.current), [])

  async function run(key: string) {
    setRunning(key)
    setError(null)
    setResult(null)
    setShown(0)
    try {
      const r = await api.runAttack(key)
      setResult(r)
      if (reduced) setShown(r.conversation.timeline.length)
      else {
        // Reveal turn by turn so the risk curve is legible. This is a replay of
        // scores the server already computed, not a re-scoring in the browser.
        let i = 0
        const step = () => {
          i += 1
          setShown(i)
          if (i < r.conversation.timeline.length) timer.current = window.setTimeout(step, 750)
        }
        timer.current = window.setTimeout(step, 250)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to run the scenario')
    } finally {
      setRunning(null)
    }
  }

  const tl = result?.conversation.timeline ?? []
  const visible = tl.slice(0, shown)
  const live = visible[visible.length - 1]
  const done = result !== null && shown >= tl.length

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl">Attack simulator</h1>
        <p className="text-xs text-ink-2">
          Each scenario plays an authored scam conversation through the real on-device detector,
          then puts the resulting payment through the real authorisation path. Nothing here is
          scripted to a conclusion — the scores and the action come from the models.
        </p>
      </div>

      <Async state={scenarios} empty="No scenarios available." skeletonRows={2}>
        {(list) => (
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {list.map((s) => (
              <button
                key={s.key}
                type="button"
                onClick={() => run(s.key)}
                disabled={running !== null}
                className="card p-3 text-left transition-colors duration-fast hover:border-accent/50 disabled:opacity-60"
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-medium">{s.title}</span>
                  <span className="text-2xs text-ink-3">{s.channel}</span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-ink-2">{s.summary}</p>
                <p className="mt-2 text-2xs text-ink-3">
                  {s.turns} turns · {running === s.key ? 'running…' : 'run scenario'}
                </p>
              </button>
            ))}
          </div>
        )}
      </Async>

      {error && (
        <p role="alert" className="rounded border border-risk-critical/30 bg-risk-critical/5 p-3 text-xs text-risk-critical">
          {error}
        </p>
      )}

      {result && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card
            title={result.title}
            subtitle={`${result.customer.name}, ${result.customer.age_band} · ${result.conversation.timeline.length} turns`}
            right={
              live ? (
                <div className="w-32">
                  <div className="num text-right text-sm">{fixed(live.cumulative_score, 3)}</div>
                  <Meter
                    value={live.cumulative_score}
                    band={
                      live.cumulative_score >= 0.8
                        ? 'critical'
                        : live.cumulative_score >= 0.5
                          ? 'high'
                          : live.cumulative_score >= 0.2
                            ? 'medium'
                            : 'low'
                    }
                  />
                  <div className="label mt-0.5 text-right">on-device risk</div>
                </div>
              ) : null
            }
          >
            <ol className="space-y-2" aria-live="polite">
              {visible.map((t) => (
                <li
                  key={t.index}
                  className={
                    t.speaker === 'scammer' || t.speaker === 'caller'
                      ? 'mr-6 rounded-lg rounded-tl-none bg-surface-2 p-2.5'
                      : 'ml-6 rounded-lg rounded-tr-none bg-accent/10 p-2.5'
                  }
                >
                  <div className="mb-0.5 flex items-center justify-between gap-2">
                    <span className="label">{t.speaker}</span>
                    <span className="num text-2xs text-ink-3">{fixed(t.cumulative_score, 3)}</span>
                  </div>
                  <p className="text-xs leading-relaxed text-ink">{t.text}</p>
                  {/*
                    Tag THIS turn's own words, not the conversation so far.
                    The API's per-turn `tactics` are cumulative, which made the
                    victim's "Ji boliye?" display an authority-impersonation
                    chip -- attributing the caller's tactic to the person being
                    scammed. In an explanation surface that is not a cosmetic
                    bug: it names the wrong party. Same rule engine as the
                    device, so what is highlighted is genuinely what fired.
                  */}
                  {tagTactics(t.text).tactics.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {tagTactics(t.text).tactics.map((x) => (
                        <span
                          key={x}
                          className="pill bg-risk-critical/10 text-risk-critical ring-risk-critical/25"
                          title={TACTIC_LABELS[x] ?? x}
                        >
                          {x.replace(/_/g, ' ')}
                        </span>
                      ))}
                    </div>
                  )}
                </li>
              ))}
              {!done && <li className="skel h-10 w-2/3" />}
            </ol>
            <p className="mt-3 rounded bg-surface-2 p-2 text-2xs text-ink-2">
              Transcript left the device:{' '}
              <strong>{result.conversation.transcript_left_device ? 'yes' : 'no'}</strong>. The
              turns above are rendered from the authored scenario held in the demo server. In a real
              deployment they would exist only on the handset; the bank would receive the envelope
              below.
            </p>
          </Card>

          <div className="space-y-4">
            <Card title="What the bank received" subtitle="The entire disclosure">
              <pre className="num overflow-x-auto rounded bg-surface-2 p-3 text-xs leading-relaxed">
{JSON.stringify(
  {
    score: Number(result.decision.conversation_envelope.conv_score.toFixed(4)),
    tactics: result.decision.conversation_envelope.tactics,
    age_minutes: Math.round(result.decision.conversation_envelope.conv_age_minutes),
    count_72h: result.decision.conversation_envelope.conv_count_72h,
  },
  null,
  2,
)}
              </pre>
            </Card>

            <Card
              title="The decision"
              subtitle={`${formatINR(result.payment.amount)} to ${result.payment.payee_id}`}
              right={<ActionPill action={result.decision.action} />}
            >
              <div className="flex items-center gap-3">
                <RiskPill band={result.decision.risk_band} score={result.decision.risk_score} />
                <span className="text-xs text-ink-2">
                  status {result.payment.status.replace(/_/g, ' ')}
                </span>
              </div>
              <div className="mt-3">
                <Meter value={result.decision.risk_score} band={result.decision.risk_band} />
              </div>

              <div className="mt-4 rounded border border-border bg-surface-2 p-3">
                <div className="label mb-1">Counterfactual</div>
                <p className="text-xs leading-relaxed text-ink">
                  {result.decision.counterfactual.statement}
                </p>
                <dl className="num mt-2 space-y-0.5 text-2xs text-ink-2">
                  <div className="flex justify-between">
                    <dt>with the conversation</dt>
                    <dd>
                      {fixed(result.decision.counterfactual.p_with_conversation, 4)} →{' '}
                      {ACTION_LABEL[result.decision.counterfactual.action_with]}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt>without it</dt>
                    <dd>
                      {fixed(result.decision.counterfactual.p_without_conversation, 4)} →{' '}
                      {ACTION_LABEL[result.decision.counterfactual.action_without]}
                    </dd>
                  </div>
                </dl>
                {!result.decision.counterfactual.changed && (
                  <p className="mt-2 text-2xs text-ink-3">
                    The action did not change. Shown anyway: a counterfactual that only appears when
                    it flatters the model is not an explanation.
                  </p>
                )}
              </div>

              <div className="mt-3">
                <div className="label mb-1">Expected cost of each action</div>
                <ul className="space-y-0.5 text-xs">
                  {Object.entries(result.decision.expected_costs)
                    .sort((a, b) => a[1] - b[1])
                    .map(([a, v], i) => (
                      <li key={a} className="flex justify-between gap-2">
                        <span className={i === 0 ? 'text-ink' : 'text-ink-2'}>
                          {ACTION_LABEL[a] ?? a}
                          {i === 0 && <span className="ml-1 text-2xs text-risk-low">chosen</span>}
                        </span>
                        <span className="num">{formatINR(v)}</span>
                      </li>
                    ))}
                </ul>
              </div>

              <Link to={`/case/${result.payment.id}`} className="btn-ghost mt-4 w-full text-center text-xs">
                Open this as a case in the console →
              </Link>
            </Card>

            {result.decision.customer_warning && (
              <Card
                title="What the customer sees"
                subtitle={`In ${result.decision.customer_warning.lang}`}
              >
                <div className="rounded border border-risk-critical/40 bg-risk-critical/5 p-3">
                  <p className="text-sm font-medium text-risk-critical">
                    {result.decision.customer_warning.headline}
                  </p>
                  <ul className="mt-2 space-y-1.5 text-xs">
                    {result.decision.customer_warning.reasons.map((r) => (
                      <li key={r.tactic}>
                        <span className="text-ink">{r.label}.</span>{' '}
                        <span className="text-ink-2">{r.rebuttal}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-2 text-xs text-ink-2">
                    {result.decision.customer_warning.action}
                  </p>
                  <p className="mt-1 text-2xs text-ink-3">
                    Helpline {result.decision.customer_warning.helpline}
                  </p>
                </div>
              </Card>
            )}

            <Card title="Why the model scored it this way">
              <ShapWaterfall explanation={result.explanation} />
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}
