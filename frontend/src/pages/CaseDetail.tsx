import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { PayeeNetwork } from '../components/PayeeNetwork'
import {
  ACTION_LABEL, ActionPill, Async, Card, Meter, RiskPill, SimulatedPill,
} from '../components/primitives'
import { ShapWaterfall } from '../components/ShapWaterfall'
import { TACTIC_LABELS } from '../detector/tactics'
import { ApiError, api, getUser } from '../lib/api'
import type { PaymentDetail } from '../lib/api'
import { fixed, formatINR, minutesLabel, relativeTime } from '../lib/format'
import { useAsync } from '../lib/hooks'

export function CaseDetail() {
  const { paymentId = '' } = useParams()
  const detail = useAsync(() => api.payment(paymentId), [paymentId])
  const convs = useAsync(
    () => (detail.data ? api.conversations(detail.data.customer_id) : Promise.resolve([])),
    [detail.data?.customer_id],
  )
  const net = useAsync(
    () => (detail.data ? api.payeeNetwork(detail.data.payee_id) : Promise.resolve(null)),
    [detail.data?.payee_id],
  )
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const user = getUser()
  const isAdmin = user?.role === 'admin'

  async function act(action: string, disposition = '') {
    setBusy(true)
    setMsg(null)
    try {
      const r = await api.caseAction(paymentId, { action, disposition, note })
      setMsg(
        `${ACTION_LABEL[action] ?? action} applied. Payment is now ${r.status.replace(/_/g, ' ')}; case ${r.case_state}${r.account_frozen ? '; account frozen' : ''}.`,
      )
      setNote('')
      detail.reload()
    } catch (e) {
      setMsg(
        e instanceof ApiError && e.status === 403
          ? 'Your role cannot do that. Blocking and escalation require an admin.'
          : e instanceof Error
            ? e.message
            : 'Action failed',
      )
    } finally {
      setBusy(false)
    }
  }

  async function sendFeedback(label: string, right: boolean) {
    setBusy(true)
    try {
      await api.feedback(paymentId, { label, was_action_right: right, comment: note })
      setMsg(`Recorded as "${label}". Stored for retraining.`)
      setNote('')
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <Link to="/queue" className="text-xs text-accent underline">
        ← Back to the queue
      </Link>

      <Async state={detail} onRetry={detail.reload} empty="Payment not found." skeletonRows={6}>
        {(p) => {
          const cf = (p.conv_envelope ?? {}) as Record<string, unknown>
          const tactics = (cf['tactics'] as string[]) ?? []
          return (
            <div className="space-y-4">
              <header className="card p-4">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h1 className="num text-lg">{p.id}</h1>
                      {p.is_simulated && <SimulatedPill />}
                    </div>
                    <p className="mt-1 text-xs text-ink-2">
                      <span className="num">{p.customer_id}</span> → <span className="num">{p.payee_id}</span>
                      {p.payee_label && ` (${p.payee_label})`} · {relativeTime(p.created_at)}
                      {p.scenario && ` · scenario: ${p.scenario.replace(/_/g, ' ')}`}
                    </p>
                  </div>
                  <div className="text-right">
                    <div className="num text-2xl">{formatINR(p.amount, true)}</div>
                    <div className="mt-1 flex items-center justify-end gap-2">
                      <RiskPill band={p.risk_band} score={p.risk_score} />
                      <ActionPill action={p.action} />
                    </div>
                    <div className="mt-1 text-2xs text-ink-3">
                      status: {p.status.replace(/_/g, ' ')}
                      {p.case && ` · case ${p.case.state}`}
                    </div>
                  </div>
                </div>
                <div className="mt-3">
                  <Meter value={p.risk_score} band={p.risk_band} />
                </div>
              </header>

              <div className="grid gap-4 lg:grid-cols-3">
                <Card
                  title="Why this score"
                  subtitle="SHAP contributions, split by channel"
                  className="lg:col-span-2"
                >
                  <ShapWaterfall explanation={p.explanation} />
                </Card>

                <div className="space-y-4">
                  <Card title="Counterfactual" subtitle="Computed, not asserted">
                    <CounterfactualPanel detail={p} />
                  </Card>

                  <Card title="What the bank was told" subtitle="The whole envelope">
                    <dl className="space-y-1.5 text-xs">
                      <Row k="Conversation seen" v={cf['conv_present'] ? 'yes' : 'no'} />
                      <Row k="Score" v={fixed(cf['conv_score'] as number, 3)} />
                      <Row
                        k="How long before"
                        v={minutesLabel(cf['conv_age_minutes'] as number)}
                      />
                      <Row k="Contacts in 72h" v={String(cf['conv_count_72h'] ?? 0)} />
                    </dl>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {tactics.length === 0 ? (
                        <span className="text-2xs text-ink-3">no tactic labels</span>
                      ) : (
                        tactics.map((t) => (
                          <span
                            key={t}
                            className="pill bg-accent/10 text-accent ring-accent/25"
                            title={TACTIC_LABELS[t] ?? t}
                          >
                            {t.replace(/_/g, ' ')}
                          </span>
                        ))
                      )}
                    </div>
                    <p className="mt-2 text-2xs text-ink-3">
                      No transcript was sent or stored. These four fields and the tactic labels are
                      everything that crossed from the handset.
                    </p>
                  </Card>

                  <Card title="Expected cost of each action" subtitle="The policy picks the minimum">
                    <ul className="space-y-1 text-xs">
                      {Object.entries(p.expected_costs)
                        .sort((a, b) => Number(a[1]) - Number(b[1]))
                        .map(([a, v], i) => (
                          <li key={a} className="flex items-center justify-between gap-2">
                            <span className={i === 0 ? 'font-medium text-ink' : 'text-ink-2'}>
                              {ACTION_LABEL[a] ?? a}
                              {i === 0 && <span className="ml-1 text-2xs text-risk-low">chosen</span>}
                            </span>
                            <span className="num">{formatINR(Number(v))}</span>
                          </li>
                        ))}
                    </ul>
                    <p className="mt-2 text-2xs text-ink-3">
                      Expected rupee cost = P(scam) × loss if we take this action on a real scam +
                      P(not scam) × friction imposed on a genuine customer. Every cost is a stated
                      assumption, swept in the research page.
                    </p>
                  </Card>
                </div>
              </div>

              <Card title="Event timeline" subtitle="Conversations the shield reported for this customer">
                <Async
                  state={convs}
                  skeletonRows={3}
                  empty="No conversations reported for this customer in the retained window."
                >
                  {(rows) => (
                    <ol className="relative space-y-3 border-l border-border pl-4">
                      {rows.map((c) => (
                        <li key={c.id} className="relative">
                          <span
                            className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full"
                            style={{
                              background:
                                c.score >= 0.5
                                  ? 'rgb(var(--risk-critical))'
                                  : c.score >= 0.2
                                    ? 'rgb(var(--risk-medium))'
                                    : 'rgb(var(--ink-3))',
                            }}
                            aria-hidden="true"
                          />
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <span className="num">{fixed(c.score, 3)}</span>
                            <span className="text-ink-2">{c.channel}</span>
                            <span className="text-ink-3">{relativeTime(c.ended_at)}</span>
                            <span className="text-ink-3">{Math.round(c.duration_seconds / 60)} min</span>
                            {c.is_simulated && <SimulatedPill />}
                          </div>
                          <div className="mt-1 flex flex-wrap gap-1">
                            {c.tactics.map((t) => (
                              <span key={t} className="pill bg-surface-2 text-ink-2 ring-border">
                                {t.replace(/_/g, ' ')}
                              </span>
                            ))}
                          </div>
                          {c.excerpt && (
                            <p className="mt-1 rounded bg-surface-2 p-2 text-2xs italic text-ink-2">
                              “{c.excerpt}”
                              <span className="ml-1 not-italic text-ink-3">
                                — simulated conversation only; redacted. Real conversations are
                                never stored.
                              </span>
                            </p>
                          )}
                        </li>
                      ))}
                    </ol>
                  )}
                </Async>
              </Card>

              <Card title="Payee network" subtitle={`Fan-in around ${p.payee_id}`}>
                <Async state={net} skeletonRows={3} empty="No network data.">
                  {(n) =>
                    n ? (
                      <PayeeNetwork focus={n.focus} nodes={n.nodes} edges={n.edges} fanIn={n.fan_in_customers} />
                    ) : (
                      <></>
                    )
                  }
                </Async>
              </Card>

              <Card title="Case actions" subtitle="These change real backend state and are audit-logged">
                <label htmlFor="note" className="label mb-1 block">
                  Note (stored on the case)
                </label>
                <textarea
                  id="note"
                  rows={2}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. called customer on registered number, confirmed she was on a call with 'CBI' for 20 minutes"
                  className="w-full rounded border border-border-strong bg-canvas px-2.5 py-1.5 text-xs"
                />
                <div className="mt-3 flex flex-wrap gap-2">
                  <button type="button" className="btn-ghost" disabled={busy} onClick={() => act('hold')}>
                    Hold
                  </button>
                  <button
                    type="button"
                    className="btn-ghost"
                    disabled={busy}
                    onClick={() => act('release', 'false_positive')}
                  >
                    Release to customer
                  </button>
                  <button
                    type="button"
                    className="btn-danger"
                    disabled={busy || !isAdmin}
                    title={isAdmin ? undefined : 'Admin role required'}
                    onClick={() => act('block', 'confirmed_scam')}
                  >
                    Block
                  </button>
                  <button
                    type="button"
                    className="btn-danger"
                    disabled={busy || !isAdmin}
                    title={isAdmin ? undefined : 'Admin role required'}
                    onClick={() => act('escalate', 'confirmed_scam')}
                  >
                    Escalate &amp; freeze account
                  </button>
                  <button type="button" className="btn-ghost" disabled={busy} onClick={() => act('close')}>
                    Close case
                  </button>
                </div>
                {!isAdmin && (
                  <p className="mt-2 text-2xs text-ink-3">
                    Signed in as <strong>{user?.role}</strong>. Blocking and freezing an account are
                    restricted to admins — enforced on the server, not just here.
                  </p>
                )}

                <div className="mt-4 border-t border-border pt-3">
                  <p className="label mb-2">Was the system right?</p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="btn-ghost text-xs"
                      disabled={busy}
                      onClick={() => sendFeedback('scam', true)}
                    >
                      Confirmed scam — action was right
                    </button>
                    <button
                      type="button"
                      className="btn-ghost text-xs"
                      disabled={busy}
                      onClick={() => sendFeedback('legitimate', false)}
                    >
                      Genuine payment — we were wrong
                    </button>
                    <button
                      type="button"
                      className="btn-ghost text-xs"
                      disabled={busy}
                      onClick={() => sendFeedback('unclear', true)}
                    >
                      Can't tell
                    </button>
                  </div>
                  <p className="mt-2 text-2xs text-ink-3">
                    Analyst labels are the only real ground truth a deployed system ever gets, so
                    they are stored for retraining rather than discarded.
                  </p>
                </div>

                {msg && (
                  <p role="status" className="mt-3 rounded bg-surface-2 p-2 text-xs text-ink">
                    {msg}
                  </p>
                )}
              </Card>
            </div>
          )
        }}
      </Async>
    </div>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-ink-2">{k}</dt>
      <dd className="num text-ink">{v}</dd>
    </div>
  )
}

/** Shown from what was STORED at authorisation time.
 *
 *  An analyst opening a case weeks later must see the counterfactual that was
 *  true when the decision was made, not one recomputed against a model that
 *  has since been retrained -- otherwise the explanation quietly stops
 *  describing the decision it exists to justify.
 */
function CounterfactualPanel({ detail }: { detail: PaymentDetail }) {
  const cf = detail.counterfactual
  const guard = detail.evidence_guard
  const ex = detail.explanation
  const totals = ex?.channel_totals
  const conv = totals?.conversation
  const pay = totals?.payment

  return (
    <div className="text-xs">
      {cf && cf.statement ? (
        <>
          <p className="leading-relaxed text-ink">{cf.statement}</p>
          <dl className="mt-2 space-y-1">
            <Row
              k="with the conversation"
              v={`${fixed(cf.p_with_conversation, 4)} → ${ACTION_LABEL[cf.action_with ?? ''] ?? cf.action_with ?? '—'}`}
            />
            <Row
              k="without it"
              v={`${fixed(cf.p_without_conversation, 4)} → ${ACTION_LABEL[cf.action_without ?? ''] ?? cf.action_without ?? '—'}`}
            />
          </dl>
          {!cf.changed && (
            <p className="mt-2 text-2xs text-ink-3">
              The action did not change. Shown anyway: a counterfactual that only appears when it
              flatters the model is not an explanation.
            </p>
          )}
        </>
      ) : (
        <p className="leading-relaxed text-ink-2">
          No counterfactual was stored for this payment. Seeded history predates the field; run a
          scenario from the attack simulator to see one.
        </p>
      )}

      {guard?.applied && (
        <div className="mt-3 rounded border border-risk-medium/40 bg-risk-medium/5 p-2">
          <div className="label mb-0.5">Evidence guard applied</div>
          <p className="text-2xs leading-relaxed text-ink-2">
            The model scored this <span className="num">{fixed(guard.model_score, 4)}</span>, below
            the <span className="num">{fixed(guard.score_used, 4)}</span> it would have had with no
            conversation at all. The conversation channel may raise risk but never lower it, so the
            higher figure was used. {guard.why}
          </p>
        </div>
      )}

      {typeof conv === 'number' && typeof pay === 'number' && (
        <dl className="mt-2 space-y-1">
          <Row k="Conversation contribution" v={`${conv >= 0 ? '+' : ''}${fixed(conv, 2)} log-odds`} />
          <Row
            k="Payment contribution"
            v={`${pay >= 0 ? '+' : ''}${fixed(pay, 2)}`}
          />
        </dl>
      )}
    </div>
  )
}
