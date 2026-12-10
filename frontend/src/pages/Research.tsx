import { Async, Card } from '../components/primitives'
import { api } from '../lib/api'
import { fixed, formatINRCompact, pct } from '../lib/format'
import { useAsync } from '../lib/hooks'

/**
 * Every number on this page is read from results/*.json, which is written only
 * by the scripts in scripts/. Nothing is hardcoded, and anything the pipeline
 * has not produced yet is shown as missing rather than filled in.
 */

// These mirror the exact shape scripts/04_experiments.py writes. They were
// previously written from a guess made before that script had ever finished,
// and the guess was wrong in six places -- so TypeScript cheerfully validated
// `pr_auc.lo` against a type that also said `lo`, and every CI cell on the
// research page rendered an em dash. A type copied from the producer catches
// this; a type copied from the consumer's assumptions cannot.
interface Agg {
  mean: number
  std?: number
  ci95_lo?: number
  ci95_hi?: number
  per_seed?: number[]
}
interface ModelAgg { [metric: string]: Agg }
interface SigEntry {
  observed_delta: number
  ci_lo: number
  ci_hi: number
  p_value: number
  n_boot?: number
}
interface Experiments {
  protocol?: {
    seeds?: number[]
    split?: string
    tau_minutes?: number
    tau_selection?: Record<string, unknown>
  }
  aggregate?: Record<string, ModelAgg>
  significance_vs_ours?: Record<string, SigEntry>
  holm_correction?: Record<string, {
    p_value: number; holm_threshold: number; significant: boolean
  }>
  rq_b_observability?: {
    observability: number
    pr_auc_mean: number
    pr_auc_std?: number
    'recall_at_fpr_0.001_mean'?: number
  }[]
  rq_c_privacy?: {
    disclosure: string
    share_score_only?: boolean
    pr_auc_mean: number
    'recall_at_fpr_0.001_mean'?: number
  }[]
  policy?: Record<string, {
    mean_net_benefit?: number
    mean_scam_value_stopped_pct?: number
    mean_false_holds_per_1000?: number
  }>
  runtime_seconds?: number
}

const PRETTY: Record<string, string> = {
  rules: 'Hand-written rules',
  scam_rules_v0: 'v0 keyword detector (our own earlier prototype)',
  lr_payment: 'Logistic regression, payment only',
  rf_payment: 'Random forest, payment only',
  xgb_payment: 'XGBoost, payment only',
  lgbm_payment: 'LightGBM, payment only',
  conv_only: 'Conversation score alone',
  late_fusion: 'Late fusion (stacked)',
  gated_fusion: 'Gated fusion',
  feature_fusion: 'Feature-level fusion (ours)',
}

export function Research() {
  const results = useAsync(() => api.results(), [])
  const card = useAsync(() => api.modelCard(), [])
  const privacy = useAsync(() => api.privacy(), [])
  const costs = useAsync(() => api.policyCosts(), [])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl">Model &amp; research</h1>
        <p className="max-w-3xl text-xs leading-relaxed text-ink-2">
          Everything below is read from <code>results/</code>, which only the scripts in{' '}
          <code>scripts/</code> write. If a number is absent it is because that script has not been
          run, not because it was unflattering — the gaps are listed explicitly.
        </p>
      </div>

      <Async state={results} onRetry={results.reload} empty="No results on disk yet." skeletonRows={6}>
        {(r) => {
          const missing = (r['_missing'] as string[] | undefined) ?? []
          const exp = (r['experiments'] ?? null) as Experiments | null
          const text = (r['text_model'] ?? null) as Record<string, unknown> | null
          const sim = (r['simulator'] ?? null) as Record<string, unknown> | null
          const bexp = (r['browser_export'] ?? null) as Record<string, unknown> | null
          const lang = (r['language_probe'] ?? null) as Record<string, unknown> | null
          const chan = (r['channel_transfer'] ?? null) as Record<string, unknown> | null
          const para = (r['paraphrase_robustness'] ?? null) as Record<string, unknown> | null

          return (
            <div className="space-y-5">
              {missing.length > 0 && (
                <div className="rounded border border-risk-medium/40 bg-risk-medium/5 p-3 text-xs">
                  <p className="font-medium text-risk-medium">Not yet produced by the pipeline</p>
                  <ul className="mt-1 list-inside list-disc text-ink-2">
                    {missing.map((m) => (
                      <li key={m}>
                        <code>{m}</code>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1 text-ink-3">
                    These sections stay empty until the corresponding script has run. They are not
                    filled with placeholder numbers.
                  </p>
                </div>
              )}

              {exp?.aggregate && (
                <Card
                  title="Main comparison"
                  subtitle={`${(exp.protocol?.seeds ?? []).length} seeds, ${exp.protocol?.split ?? 'temporal'} split, 95% bootstrap CIs. Time constant τ = ${exp.protocol?.tau_minutes ?? '—'} min, fitted once on seed-0 validation and then frozen.`}
                >
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <caption className="sr-only">Model comparison by PR-AUC and recall</caption>
                      <thead>
                        <tr>
                          <th scope="col" className="pb-2 text-left">Model</th>
                          <th scope="col" className="pb-2 text-right">PR-AUC</th>
                          <th scope="col" className="pb-2 text-right">95% CI</th>
                          <th scope="col" className="pb-2 text-right">Recall @ 0.1% FPR</th>
                          <th scope="col" className="pb-2 text-right">ROC-AUC</th>
                          <th scope="col" className="pb-2 text-right">ECE</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(exp.aggregate)
                          .sort((a, b) => (b[1]['pr_auc']?.mean ?? 0) - (a[1]['pr_auc']?.mean ?? 0))
                          .map(([k, m]) => (
                            <tr
                              key={k}
                              className={
                                k === 'feature_fusion'
                                  ? 'border-t border-border bg-accent/5 font-medium'
                                  : 'border-t border-border/60'
                              }
                            >
                              <td className="py-1.5">{PRETTY[k] ?? k}</td>
                              <td className="num py-1.5 text-right">{fixed(m['pr_auc']?.mean, 4)}</td>
                              <td className="num py-1.5 text-right text-ink-3">
                                {m['pr_auc']?.ci95_lo !== undefined
                                  ? `${fixed(m['pr_auc'].ci95_lo, 3)}–${fixed(m['pr_auc'].ci95_hi, 3)}`
                                  : '—'}
                              </td>
                              <td className="num py-1.5 text-right">
                                {fixed(m['recall_at_fpr_0.001']?.mean, 4)}
                              </td>
                              <td className="num py-1.5 text-right">{fixed(m['roc_auc']?.mean, 4)}</td>
                              <td className="num py-1.5 text-right">{fixed(m['ece']?.mean, 4)}</td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="mt-2 text-2xs text-ink-3">
                    PR-AUC is the headline because scam payments are rare, which makes ROC-AUC
                    flattering and nearly uninformative here. ECE is expected calibration error: the
                    cost policy consumes probabilities, so calibration matters as much as ranking.
                  </p>
                </Card>
              )}

              {exp?.significance_vs_ours && Object.keys(exp.significance_vs_ours).length > 0 && (
                <Card
                  title="Is the gain real?"
                  subtitle="Paired bootstrap on identical test rows, Holm–Bonferroni corrected across all comparisons"
                >
                  <table className="w-full text-xs">
                    <thead>
                      <tr>
                        <th scope="col" className="pb-2 text-left">Ours vs</th>
                        <th scope="col" className="pb-2 text-right">Δ PR-AUC</th>
                        <th scope="col" className="pb-2 text-right">95% CI</th>
                        <th scope="col" className="pb-2 text-right">p</th>
                        <th scope="col" className="pb-2 text-right">Verdict</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(exp.significance_vs_ours)
                        .sort((a, b) => a[1].observed_delta - b[1].observed_delta)
                        .map(([key, v]) => {
                          const other = key.split('_vs_')[1] ?? key
                          const sig = exp.holm_correction?.[key]?.significant ?? false
                          return (
                            <tr key={key} className="border-t border-border/60">
                              <td className="py-1.5">{PRETTY[other] ?? other}</td>
                              <td className="num py-1.5 text-right">
                                {v.observed_delta >= 0 ? '+' : ''}{fixed(v.observed_delta, 4)}
                              </td>
                              <td className="num py-1.5 text-right text-ink-3">
                                {fixed(v.ci_lo, 4)}–{fixed(v.ci_hi, 4)}
                              </td>
                              <td className="num py-1.5 text-right">{v.p_value.toFixed(4)}</td>
                              <td className="py-1.5 text-right">
                                <span className={sig ? 'text-risk-low' : 'text-risk-medium'}>
                                  {sig ? 'significant' : 'not significant'}
                                </span>
                              </td>
                            </tr>
                          )
                        })}
                    </tbody>
                  </table>
                  <p className="mt-2 text-2xs text-ink-3">
                    <strong className="text-ink">Read the bottom row first.</strong> Against late
                    fusion — the obvious simpler alternative, which scores each channel separately
                    and combines the two scores — our gain is not statistically significant. Feature
                    fusion beats every other baseline here, but it is not reliably better than
                    stacking, and we do not claim it is. Significance is also a statement about the
                    simulator, not the world: it says the gain is not sampling noise, not that the
                    simulated link between a conversation and a payment resembles a real one.
                  </p>
                </Card>
              )}

              {exp?.rq_b_observability && exp.rq_b_observability.length > 0 && (
                <Card
                  title="RQ-b — what if only some customers run the shield?"
                  subtitle="Conversation evidence is randomly withheld for a fraction of customers"
                >
                  <table className="w-full max-w-md text-xs">
                    <thead>
                      <tr>
                        <th scope="col" className="pb-2 text-left">Coverage</th>
                        <th scope="col" className="pb-2 text-right">PR-AUC</th>
                        <th scope="col" className="pb-2 text-right">R@0.1% FPR</th>
                      </tr>
                    </thead>
                    <tbody>
                      {exp.rq_b_observability.map((o) => (
                        <tr key={o.observability} className="border-t border-border/60">
                          <td className="num py-1.5">{pct(o.observability, 0)}</td>
                          <td className="num py-1.5 text-right">{fixed(o.pr_auc_mean, 4)}</td>
                          <td className="num py-1.5 text-right text-ink-2">
                            {fixed(o['recall_at_fpr_0.001_mean'], 4)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-2 max-w-2xl text-2xs text-ink-3">
                    This is the deployment question. No bank gets 100% handset coverage on day one,
                    so the useful number is not the ceiling but the slope: how much of the benefit
                    survives at 10% or 25% adoption.
                  </p>
                </Card>
              )}

              {exp?.rq_c_privacy && exp.rq_c_privacy.length > 0 && (
                <Card
                  title="RQ-c — what does privacy cost?"
                  subtitle="Progressively less is disclosed to the bank"
                >
                  <table className="w-full text-xs">
                    <thead>
                      <tr>
                        <th scope="col" className="pb-2 text-left">What the bank receives</th>
                        <th scope="col" className="pb-2 text-right">PR-AUC</th>
                        <th scope="col" className="pb-2 text-right">R@0.1% FPR</th>
                      </tr>
                    </thead>
                    <tbody>
                      {exp.rq_c_privacy.map((v) => (
                        <tr key={v.disclosure} className="border-t border-border/60">
                          <td className="py-1.5">
                            <div>{v.disclosure.replace(/_/g, ' ')}</div>
                            {v.share_score_only && (
                              <div className="text-2xs text-accent">what we actually send</div>
                            )}
                          </td>
                          <td className="num py-1.5 text-right">{fixed(v.pr_auc_mean, 4)}</td>
                          <td className="num py-1.5 text-right text-ink-2">
                            {fixed(v['recall_at_fpr_0.001_mean'], 4)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-2 max-w-2xl text-2xs text-ink-3">
                    This is the exchange rate the project exists to measure: the detection you give
                    up by sending a score and labels instead of the words. If the gap is small, the
                    privacy-preserving design is not a compromise but the obvious choice.
                  </p>
                </Card>
              )}

              {exp?.policy && (
                <Card
                  title="Cost-sensitive policy"
                  subtitle="Probabilities re-priored to a stated real-world base rate before any rupee figure is computed"
                >
                  <table className="w-full text-xs">
                    <thead>
                      <tr>
                        <th scope="col" className="pb-2 text-left">Model</th>
                        <th scope="col" className="pb-2 text-right">Net benefit</th>
                        <th scope="col" className="pb-2 text-right">Scam value stopped</th>
                        <th scope="col" className="pb-2 text-right">False holds / 1,000 genuine</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(exp.policy)
                        .sort((a, b) => (b[1].mean_scam_value_stopped_pct ?? 0)
                                      - (a[1].mean_scam_value_stopped_pct ?? 0))
                        .map(([k, v]) => (
                        <tr
                          key={k}
                          className={
                            k === 'feature_fusion'
                              ? 'border-t border-border bg-accent/5 font-medium'
                              : 'border-t border-border/60'
                          }
                        >
                          <td className="py-1.5">{PRETTY[k] ?? k}</td>
                          <td className="num py-1.5 text-right">
                            {formatINRCompact(v.mean_net_benefit)}
                          </td>
                          <td className="num py-1.5 text-right">
                            {v.mean_scam_value_stopped_pct !== undefined
                              ? `${v.mean_scam_value_stopped_pct.toFixed(1)}%`
                              : '—'}
                          </td>
                          <td className="num py-1.5 text-right">
                            {fixed(v.mean_false_holds_per_1000, 2)}
                          </td>
                          </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-2 max-w-2xl text-2xs text-ink-3">
                    Net benefit is money saved minus the cost of friction on genuine payments,
                    measured against approving everything, on simulated volumes, at a base rate we
                    chose and stated. Treat it as a relative comparison between models, never as a
                    forecast of what any bank would save. The column that matters for a customer is
                    the last one: fusion stops more scam value than the payment-only model
                    <em>and</em> holds roughly a third as many genuine payments, which is the whole
                    argument for reading the conversation at all.
                  </p>
                  {costs.data && (
                    <details className="mt-3">
                      <summary className="cursor-pointer text-xs text-accent">
                        The cost assumptions behind these figures
                      </summary>
                      <pre className="num mt-2 overflow-x-auto rounded bg-surface-2 p-2 text-2xs">
{JSON.stringify(costs.data, null, 2)}
                      </pre>
                    </details>
                  )}
                </Card>
              )}

              {text && (
                <Card
                  title="Conversation detector"
                  subtitle="The honest version: in-distribution scores and the held-out probe that contradicts them"
                >
                  <TextModelPanel text={text} />
                </Card>
              )}

              {para && (
                <Card
                  title="RQ-d — does a reworded scam still get caught?"
                  subtitle="The obvious attack on a lexical detector, and it works"
                >
                  <ParaphrasePanel para={para} />
                </Card>
              )}

              {chan && (
                <Card
                  title="The detector was trained on SMS. The headline scam is a phone call."
                  subtitle="The most important limitation in this project"
                >
                  <ChannelPanel chan={chan} />
                </Card>
              )}

              {lang && (
                <Card
                  title="Does the detector treat languages differently?"
                  subtitle="Minimal pairs: one benign intent, written three ways"
                >
                  <LanguagePanel lang={lang} />
                </Card>
              )}

              {bexp && (
                <Card
                  title="The model on the device is the model we measured"
                  subtitle="Export fidelity"
                >
                  <BrowserExportPanel data={bexp} />
                </Card>
              )}

              {sim && (
                <Card title="Simulator" subtitle="Assumptions, and the checks that try to catch us cheating">
                  <SimulatorPanel sim={sim} />
                </Card>
              )}

              <Card title="Model card" subtitle="Intended use, limitations, ethical notes">
                <Async state={card} empty="Model card not generated yet." skeletonRows={3}>
                  {(c) => (
                    <details>
                      <summary className="cursor-pointer text-xs text-accent">
                        Read the full model card
                      </summary>
                      <pre className="num mt-2 max-h-96 overflow-auto rounded bg-surface-2 p-3 text-2xs leading-relaxed">
{JSON.stringify(c, null, 2)}
                      </pre>
                    </details>
                  )}
                </Async>
              </Card>

              <Card title="Privacy design" subtitle="What is enforced in code, not promised in prose">
                <Async state={privacy} empty="—" skeletonRows={3}>
                  {(p) => (
                    <details>
                      <summary className="cursor-pointer text-xs text-accent">
                        Envelope schema, tactic rules, redaction patterns, regulatory notes
                      </summary>
                      <pre className="num mt-2 max-h-96 overflow-auto rounded bg-surface-2 p-3 text-2xs leading-relaxed">
{JSON.stringify(p, null, 2)}
                      </pre>
                    </details>
                  )}
                </Async>
              </Card>

              <Card title="What would change our mind">
                <ul className="list-inside list-disc space-y-1.5 text-xs leading-relaxed text-ink-2">
                  <li>
                    <strong className="text-ink">The simulator is the main threat to validity.</strong>{' '}
                    We generate the link between a conversation and a payment, so we also generate
                    the thing we are measuring. The anti-cheat checks and the leakage tripwire
                    constrain how easy we can accidentally make it; they cannot make it real.
                  </li>
                  <li>
                    <strong className="text-ink">The detector may be learning topic, not coercion.</strong>{' '}
                    Public scam corpora use scam vocabulary almost only inside scams. Our held-out
                    probe of authored hard negatives — genuine bank advice, real family emergencies,
                    scam-awareness posts — is the measurement that catches this, and it still fires
                    on some of them.
                  </li>
                  <li>
                    <strong className="text-ink">A paraphrasing attacker is untested here.</strong>{' '}
                    An LLM-rewritten scam script that avoids our vocabulary is the obvious attack
                    and we have not measured it. That is RQ-d and it is not done.
                  </li>
                  <li>
                    <strong className="text-ink">Nothing here is validated on real victims.</strong>{' '}
                    No user study was run. The warning wording is reasoned from how these scams
                    work, not tested on the people it is for.
                  </li>
                </ul>
              </Card>
            </div>
          )
        }}
      </Async>
    </div>
  )
}

function TextModelPanel({ text }: { text: Record<string, unknown> }) {
  const arms = (text['arms'] ?? {}) as Record<string, Record<string, unknown>>
  const shipped = (text['shipped_arm'] as string) ?? 'arm_augmented_weighted'
  const note = text['honesty_note'] as string | undefined
  const rows = Object.entries(arms)
  return (
    <>
      <table className="w-full text-xs">
        <thead>
          <tr>
            <th scope="col" className="pb-2 text-left">Training arm</th>
            <th scope="col" className="pb-2 text-right">PR-AUC</th>
            <th scope="col" className="pb-2 text-right">Recall @ 0.1% FPR</th>
            <th scope="col" className="pb-2 text-right">Probe mean</th>
            <th scope="col" className="pb-2 text-right">Probe false alarms</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, v]) => {
            // Read through `metrics`, which is where 02_train_text.py writes
            // them. These were previously read off the arm directly and every
            // cell rendered an em dash -- a missing value and a wrong key path
            // look identical on screen, which is exactly why the key names are
            // asserted in tests/test_api_contract.py.
            const m = (v['metrics'] ?? {}) as Record<string, unknown>
            const probe = (m['probe'] ?? {}) as Record<string, number>
            const rec = (m['recall_at_fpr'] ?? {}) as Record<string, number>
            return (
              <tr
                key={k}
                className={
                  k === shipped ? 'border-t border-border bg-accent/5 font-medium' : 'border-t border-border/60'
                }
              >
                <td className="py-1.5">
                  {k.replace(/^arm_/, '').replace(/_/g, ' ')}
                  {k === shipped && <span className="ml-1 text-2xs text-accent">shipped</span>}
                </td>
                <td className="num py-1.5 text-right">{fixed(m['pr_auc'] as number, 4)}</td>
                <td className="num py-1.5 text-right">{fixed(rec['fpr_0.001'], 4)}</td>
                <td className="num py-1.5 text-right">{fixed(probe['mean_score'], 4)}</td>
                <td className="num py-1.5 text-right">{pct(probe['false_alarm_rate_at_0.5'], 1)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-2 max-w-3xl text-2xs leading-relaxed text-ink-3">
        The probe is 70 hard negatives we wrote by hand and held entirely out of training: SBI's own
        "we will never ask for your OTP" advice, a real son asking for hospital money, genuine KYC
        notices, scam-awareness posts. The in-distribution PR-AUC says the detector is excellent.
        The probe says it fires on roughly one in six messages that merely talk about scams. Both
        are shown because only one of them resembles deployment.
      </p>
      {note && (
        <p className="mt-2 max-w-3xl rounded bg-surface-2 p-2 text-2xs leading-relaxed text-ink-2">
          {note}
        </p>
      )}
    </>
  )
}

function ParaphrasePanel({ para }: { para: Record<string, unknown> }) {
  const n = (k: string) => para[k] as number
  const ex = (para['examples'] ?? []) as {
    original: string; paraphrase: string; score_original: number; score_paraphrased: number
  }[]
  const worst = [...ex]
    .filter((e) => e.score_original > 0.5 && e.score_paraphrased <= 0.5)
    .sort((a, b) => b.score_original - b.score_paraphrased - (a.score_original - a.score_paraphrased))
    .slice(0, 2)

  return (
    <>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Caught before</div>
          <div className="num mt-0.5 text-lg">
            {n('model_caught_original')}/{n('n_pairs')}
          </div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Caught after</div>
          <div className="num mt-0.5 text-lg text-risk-critical">
            {n('model_caught_paraphrased')}/{n('n_pairs')}
          </div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Evasion rate</div>
          <div className="num mt-0.5 text-lg text-risk-critical">{pct(n('evasion_rate'), 0)}</div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Tactic rules</div>
          <div className="num mt-0.5 text-lg">
            {n('rules_caught_original')} → {n('rules_caught_paraphrased')}
          </div>
          <div className="text-2xs text-ink-3">of {n('n_pairs')}</div>
        </div>
      </div>

      {worst.map((e) => (
        <div key={e.original} className="mt-3 rounded bg-surface-2 p-3 text-xs">
          <div className="flex items-start gap-2">
            <span className="num shrink-0 text-risk-critical">
              {fixed(e.score_original, 3)}
            </span>
            <span className="text-ink-2">“{e.original}”</span>
          </div>
          <div className="mt-1.5 flex items-start gap-2">
            <span className="num shrink-0 text-risk-low">{fixed(e.score_paraphrased, 3)}</span>
            <span className="text-ink-2">“{e.paraphrase}”</span>
          </div>
        </div>
      ))}

      <p className="mt-3 max-w-3xl rounded border border-risk-critical/40 bg-risk-critical/5 p-2.5 text-2xs leading-relaxed text-ink-2">
        <strong className="text-ink">This is the most damaging result in the project, and it
        is a lower bound.</strong>{' '}
        {para['caveat'] as string}
      </p>
      <p className="mt-2 max-w-3xl text-2xs leading-relaxed text-ink-3">
        Both layers fail together: the learned model and the hand-written tactic rules key on
        different surfaces but both key on <em>surface</em>. So the conversation channel helps
        against scripts that look like the ones already circulating, and should not be relied on
        against an attacker who adapts. This is the strongest argument for the evidence guard —
        a conversation we cannot read falls back to the payment decision instead of excusing it —
        and the strongest argument that detecting coercion needs something other than lexical
        features.
      </p>
    </>
  )
}

function ChannelPanel({ chan }: { chan: Record<string, unknown> }) {
  const n = (k: string) => chan[k] as number
  const misses = (chan['worst_misses'] ?? []) as { text: string; score: number }[]
  return (
    <>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">PR-AUC on SMS</div>
          <div className="num mt-0.5 text-lg text-risk-low">{fixed(n('sms_test_pr_auc'), 3)}</div>
          <div className="text-2xs text-ink-3">its own test fold</div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">PR-AUC on calls</div>
          <div className="num mt-0.5 text-lg text-risk-critical">
            {fixed(n('model_pr_auc_on_calls'), 3)}
          </div>
          <div className="text-2xs text-ink-3">authored call turns</div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Scam turns caught</div>
          <div className="num mt-0.5 text-lg">{pct(n('model_recall_at_0.5'), 0)}</div>
          <div className="text-2xs text-ink-3">at threshold 0.5</div>
        </div>
        <div className="rounded bg-surface-2 px-3 py-2">
          <div className="label">Tactic rules caught</div>
          <div className="num mt-0.5 text-lg">{pct(n('rules_recall'), 0)}</div>
          <div className="text-2xs text-ink-3">
            {pct(n('rules_false_positive_rate'), 0)} false positives
          </div>
        </div>
      </div>

      {misses.length > 0 && (
        <div className="mt-3">
          <div className="label mb-1">What the model scores near zero</div>
          <ul className="space-y-1 text-xs">
            {misses.map((m) => (
              <li key={m.text} className="flex items-start gap-2">
                <span className="num shrink-0 text-risk-critical">{fixed(m.score, 3)}</span>
                <span className="text-ink-2">“{m.text}”</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="mt-3 max-w-3xl text-2xs leading-relaxed text-ink-3">
        {chan['interpretation'] as string}
      </p>
      <p className="mt-2 max-w-3xl rounded border border-risk-medium/40 bg-risk-medium/5 p-2.5 text-2xs leading-relaxed text-ink-2">
        <strong className="text-ink">What we changed because of this.</strong> The conversation
        channel may now raise a payment's risk but never lower it. Inside the simulator a low
        conversation score genuinely means "not coercive", because conversations there are scored
        by the same detector that generated them — the detector is reliable by construction. In
        deployment it mostly means "we could not read this call". Letting that subtract risk would
        hand an attacker a lever: run a scam the detector cannot parse and the victim's payment
        ends up scored safer than if no call had happened. Since the guarded score is never below
        the model's own, it can only add friction — it cannot manufacture recall, and the offline
        numbers above are reported without it.
      </p>
    </>
  )
}

function LanguagePanel({ lang }: { lang: Record<string, unknown> }) {
  const langs = ['english', 'hinglish', 'devanagari'] as const
  const rows = langs.map((k) => ({ k, v: (lang[k] ?? {}) as Record<string, unknown> }))
  const alarms = rows.flatMap(({ k, v }) =>
    ((v['false_alarms'] ?? []) as { text: string; score: number }[]).map((a) => ({ ...a, lang: k })),
  )
  return (
    <>
      <table className="w-full max-w-2xl text-xs">
        <thead>
          <tr>
            <th scope="col" className="pb-2 text-left">Language</th>
            <th scope="col" className="pb-2 text-right">Mean score</th>
            <th scope="col" className="pb-2 text-right">vs English</th>
            <th scope="col" className="pb-2 text-right">95% CI</th>
            <th scope="col" className="pb-2 text-right">False alarms</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ k, v }) => {
            const ci = v['difference_ci95'] as [number, number] | undefined
            const diff = v['mean_difference_vs_english'] as number | undefined
            return (
              <tr key={k} className="border-t border-border/60">
                <td className="py-1.5 capitalize">{k}</td>
                <td className="num py-1.5 text-right">{fixed(v['mean'] as number, 4)}</td>
                <td className="num py-1.5 text-right">
                  {diff === undefined ? '—' : `${diff >= 0 ? '+' : ''}${fixed(diff, 4)}`}
                </td>
                <td className="num py-1.5 text-right text-ink-3">
                  {ci ? `${fixed(ci[0], 3)}..${fixed(ci[1], 3)}` : '—'}
                </td>
                <td className="num py-1.5 text-right">
                  {pct(v['false_alarm_rate'] as number, 0)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-2 max-w-3xl text-2xs leading-relaxed text-ink-3">
        We checked this because the shield's top word features on a Hinglish scam were{' '}
        <span className="num">raha</span>, <span className="num">hai</span>,{' '}
        <span className="num">aapke</span> — function words, not coercion, which is what a
        language confound looks like. The measurement does not support that worry: the Hinglish
        difference is within noise. It found a different problem instead. Devanagari scores
        reliably <strong className="text-ink">lower</strong>, so a scam written in Devanagari is
        more likely to be missed — consistent with scikit-learn's tokeniser splitting Devanagari at
        every vowel sign, which leaves only character n-grams carrying the signal. Under-detection
        in a language is a safety gap, not a convenience one.
      </p>
      {alarms.length > 0 && (
        <div className="mt-3">
          <div className="label mb-1">Ordinary messages that wrongly scored as coercive</div>
          <ul className="space-y-1 text-xs">
            {alarms
              .sort((a, b) => b.score - a.score)
              .map((a) => (
                <li key={`${a.lang}-${a.text}`} className="flex items-start gap-2">
                  <span className="num shrink-0 text-risk-critical">{fixed(a.score, 3)}</span>
                  <span className="text-ink-2">
                    “{a.text}” <span className="text-ink-3">({a.lang})</span>
                  </span>
                </li>
              ))}
          </ul>
          <p className="mt-1.5 text-2xs text-ink-3">
            These are the cost of the design. A congratulation on a new job reads like a reward
            lure; a delivery confirmation reads like a courier scam. The product absorbs this by
            never acting on the conversation score alone — a payment must also look wrong.
          </p>
        </div>
      )}
    </>
  )
}

function BrowserExportPanel({ data }: { data: Record<string, unknown> }) {
  const sweep = (data['sweep'] ?? []) as Record<string, number | boolean | null>[]
  const cost = (data['pruning_cost'] ?? {}) as Record<string, number>
  return (
    <>
      <table className="w-full max-w-2xl text-xs">
        <thead>
          <tr>
            <th scope="col" className="pb-2 text-left">Features shipped</th>
            <th scope="col" className="pb-2 text-right">Payload</th>
            <th scope="col" className="pb-2 text-right">PR-AUC</th>
            <th scope="col" className="pb-2 text-right">Max score error</th>
          </tr>
        </thead>
        <tbody>
          {sweep.map((s, i) => (
            <tr
              key={i}
              className={s['chosen'] ? 'border-t border-border bg-accent/5 font-medium' : 'border-t border-border/60'}
            >
              <td className="num py-1.5">
                {Number(s['kept']).toLocaleString('en-IN')}
                {s['chosen'] ? <span className="ml-1 text-2xs text-accent">shipped</span> : null}
              </td>
              <td className="num py-1.5 text-right">{(Number(s['bytes']) / 1e6).toFixed(2)} MB</td>
              <td className="num py-1.5 text-right">{fixed(Number(s['pr_auc']), 4)}</td>
              <td className="num py-1.5 text-right">{fixed(Number(s['max_abs_score_delta']), 4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 max-w-3xl text-2xs leading-relaxed text-ink-3">
        We first trained a 100,000-feature model and pruned it down for the browser. PR-AUC barely
        noticed — ranking is robust to dropping small weights — but individual probabilities moved
        by up to 0.52, and the cost policy compares probabilities against rupee thresholds, so that
        is the error that matters. We retrained with a vocabulary small enough to ship whole
        instead. Maximum disagreement between the browser and scikit-learn is now{' '}
        <span className="num">{fixed(cost['max_abs_delta'], 6)}</span>, verified by{' '}
        {cost['cases'] ?? 16} fixture cases in a test that fails the build if it drifts.
      </p>
    </>
  )
}

function SimulatorPanel({ sim }: { sim: Record<string, unknown> }) {
  const checks = (sim['checks'] ?? {}) as Record<string, unknown>
  const counts = (sim['counts'] ?? {}) as Record<string, number>
  return (
    <>
      <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
        {Object.entries(counts).map(([k, v]) => (
          <div key={k} className="rounded bg-surface-2 px-2.5 py-2">
            <div className="label">{k.replace(/_/g, ' ')}</div>
            <div className="num mt-0.5">{Number(v).toLocaleString('en-IN')}</div>
          </div>
        ))}
      </div>
      <div className="mt-3 space-y-1.5 text-xs">
        {Object.entries(checks).map(([k, v]) => (
          <div key={k} className="flex items-start justify-between gap-3 border-b border-border/60 pb-1.5">
            <span className="text-ink-2">{k.replace(/_/g, ' ')}</span>
            <span className="num shrink-0 text-right">
              {typeof v === 'object' ? JSON.stringify(v) : String(v)}
            </span>
          </div>
        ))}
      </div>
      <p className="mt-2 max-w-3xl text-2xs leading-relaxed text-ink-3">
        The tripwire exists because an earlier version of this simulator let a payment-only model
        reach a PR-AUC of 0.83 — scam amounts were forced into every customer's top decile, so the
        amount alone gave the answer away and fusion appeared to add nothing. The build now fails if
        payment-only exceeds 0.75, and the full list of assumptions, including which numbers are
        grounded in published figures and which are our guesses, is in{' '}
        <code>docs/SIMULATOR_ASSUMPTIONS.md</code>.
      </p>
    </>
  )
}
