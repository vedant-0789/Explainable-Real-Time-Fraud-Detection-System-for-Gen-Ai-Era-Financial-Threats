import { useEffect, useState } from 'react'
import { ACTION_LABEL, Card } from '../components/primitives'
import { CoercionDetector, loadDetector } from '../detector/tfidf'
import { tagTactics } from '../detector/tactics'
import { DEMO_CUSTOMER_ID, api } from '../lib/api'
import type { Decision } from '../lib/api'
import { formatINR } from '../lib/format'

/**
 * The customer's side. A simulated UPI payment, and the warning the policy
 * produces when the conversation evidence says this is a coerced transfer.
 *
 * The warning does not say "this payment is risky". It names the specific
 * tactic that was used and rebuts it, because a victim mid-scam has already
 * been told by the "officer" that the bank will try to stop them. A generic
 * warning is the one thing the scammer has prepared them for.
 */

const PRESET = {
  none: { label: 'No call beforehand', text: '' },
  scam: {
    label: 'After a "digital arrest" call',
    text: 'Main Cyber Crime Branch se Inspector bol raha hoon. Aapke naam par FIR hai, kisi ko batana mat, turant is safe account mein paisa transfer kijiye warna arrest ho jayega.',
  },
  genuine: {
    label: 'After a genuine family call',
    text: 'Beta main ghar pahunch gaya hoon, bijli ka bill bhar dena aaj, 2400 rupaye ka hai, baad mein de dunga.',
  },
} as const

export function PhoneView() {
  const [amount, setAmount] = useState(85000)
  const [payee, setPayee] = useState('newpayee@okaxis')
  const [preset, setPreset] = useState<keyof typeof PRESET>('scam')
  const [detector, setDetector] = useState<CoercionDetector | null>(null)
  const [decision, setDecision] = useState<Decision | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [held, setHeld] = useState(false)

  useEffect(() => {
    loadDetector().then(setDetector).catch(() => setDetector(null))
  }, [])

  async function pay() {
    setBusy(true)
    setError(null)
    setDecision(null)
    setHeld(false)
    try {
      const convText = PRESET[preset].text
      if (convText && detector) {
        // Scored HERE, on the device. Only the envelope is posted.
        const score = detector.score(convText)
        const { tactics } = tagTactics(convText)
        await api.submitEnvelope({
          customer_id: DEMO_CUSTOMER_ID,
          score,
          tactics,
          channel: 'call',
          duration_seconds: 900,
        })
      }
      const d = await api.authorise({
        customer_id: DEMO_CUSTOMER_ID,
        amount,
        payee_id: payee,
        payee_label: 'New payee',
        is_new_device: false,
        screen_share_active: preset === 'scam',
        session_seconds: preset === 'scam' ? 1500 : 90,
        amount_edits: preset === 'scam' ? 2 : 0,
      })
      setDecision(d)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Payment failed')
    } finally {
      setBusy(false)
    }
  }

  const w = decision?.customer_warning

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl">Customer phone view</h1>
        <p className="text-xs text-ink-2">
          A simulated UPI payment from the victim's side. The conversation is scored in this tab;
          only the envelope is sent.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <div className="mx-auto w-full max-w-sm">
          <div className="overflow-hidden rounded-[2rem] border-4 border-ink/80 bg-canvas shadow-lift">
            <div className="flex items-center justify-between bg-surface-2 px-4 py-1.5 text-2xs text-ink-2">
              <span>9:41</span>
              <span>Demo UPI</span>
            </div>
            <div className="space-y-3 p-4">
              <div>
                <label htmlFor="amt" className="label mb-1 block">
                  Amount
                </label>
                <input
                  id="amt"
                  type="number"
                  min={1}
                  max={500000}
                  value={amount}
                  onChange={(e) => setAmount(Math.max(1, Number(e.target.value) || 0))}
                  className="num w-full rounded border border-border-strong bg-canvas px-2.5 py-2 text-lg"
                />
                <p className="mt-1 text-2xs text-ink-3">{formatINR(amount)}</p>
              </div>
              <div>
                <label htmlFor="payee" className="label mb-1 block">
                  Pay to (UPI ID)
                </label>
                <input
                  id="payee"
                  value={payee}
                  onChange={(e) => setPayee(e.target.value)}
                  className="num w-full rounded border border-border-strong bg-canvas px-2.5 py-1.5 text-sm"
                />
              </div>
              <fieldset>
                <legend className="label mb-1">Context before this payment</legend>
                <div className="space-y-1">
                  {(Object.keys(PRESET) as (keyof typeof PRESET)[]).map((k) => (
                    <label key={k} className="flex items-center gap-2 text-xs">
                      <input
                        type="radio"
                        name="preset"
                        checked={preset === k}
                        onChange={() => setPreset(k)}
                      />
                      {PRESET[k].label}
                    </label>
                  ))}
                </div>
              </fieldset>
              <button type="button" className="btn-primary w-full" onClick={pay} disabled={busy}>
                {busy ? 'Authorising…' : `Pay ${formatINR(amount)}`}
              </button>

              {error && (
                <p role="alert" className="text-xs text-risk-critical">
                  {error}
                </p>
              )}

              {decision && !held && (
                <div
                  className={
                    decision.action === 'approve'
                      ? 'rounded border border-risk-low/40 bg-risk-low/5 p-3'
                      : 'rounded border border-risk-critical/40 bg-risk-critical/5 p-3'
                  }
                  role="alert"
                >
                  {decision.action === 'approve' ? (
                    <>
                      <p className="text-sm font-medium text-risk-low">Payment sent</p>
                      <p className="mt-1 text-xs text-ink-2">
                        {formatINR(amount)} paid to {payee}. Nothing about this looked coerced.
                      </p>
                    </>
                  ) : w ? (
                    <>
                      <p className="text-sm font-medium text-risk-critical">{w.headline}</p>
                      <ul className="mt-2 space-y-2 text-xs">
                        {w.reasons.map((r) => (
                          <li key={r.tactic}>
                            <span className="text-ink">{r.label}.</span>{' '}
                            <span className="text-ink-2">{r.rebuttal}</span>
                          </li>
                        ))}
                      </ul>
                      <p className="mt-2 text-xs text-ink">{w.action}</p>
                      <div className="mt-3 flex flex-col gap-1.5">
                        <button
                          type="button"
                          className="btn-primary w-full text-xs"
                          onClick={() => setHeld(true)}
                        >
                          Stop and hold my money
                        </button>
                        <button
                          type="button"
                          className="btn-ghost w-full text-xs"
                          onClick={() => setHeld(true)}
                        >
                          I want to continue anyway
                        </button>
                      </div>
                      <p className="mt-2 text-2xs text-ink-3">Helpline {w.helpline}</p>
                    </>
                  ) : (
                    <>
                      <p className="text-sm font-medium text-risk-high">
                        {ACTION_LABEL[decision.action]} — extra checks needed
                      </p>
                      <p className="mt-1 text-xs text-ink-2">
                        This payment was not completed. An analyst will review it.
                      </p>
                    </>
                  )}
                </div>
              )}

              {held && (
                <div className="rounded border border-risk-high/40 bg-risk-high/5 p-3" role="status">
                  <p className="text-sm font-medium text-risk-high">
                    Held for a cooling-off period
                  </p>
                  <p className="mt-1 text-xs text-ink-2">
                    Your money has not moved. Nothing will happen for the next few hours, which is
                    time a real officer would never refuse you. If the caller said you must act
                    immediately, that was the scam.
                  </p>
                  <p className="mt-2 text-2xs text-ink-3">
                    A hold is not a refusal: the payment can be released from the analyst console,
                    and in a real deployment the customer could release it themselves after the
                    window.
                  </p>
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="space-y-4">
          {PRESET[preset].text && (
            <Card title="The conversation that will be scored here" subtitle="Never sent to the server">
              <p className="rounded bg-surface-2 p-3 text-xs italic leading-relaxed text-ink-2">
                “{PRESET[preset].text}”
              </p>
              {detector && (
                <p className="num mt-2 text-2xs text-ink-3">
                  on-device score {detector.score(PRESET[preset].text).toFixed(4)} · tactics{' '}
                  {tagTactics(PRESET[preset].text).tactics.join(', ') || 'none'}
                </p>
              )}
            </Card>
          )}

          <Card title="Why the warning is written this way">
            <ul className="list-inside list-disc space-y-1.5 text-xs leading-relaxed text-ink-2">
              <li>
                It names the tactic the caller actually used, in the order of how diagnostic the
                tactic is, rather than giving the same text to everybody.
              </li>
              <li>
                It rebuts the specific lie. "A real police officer cannot ask you to transfer money
                to a safe account" is checkable; "this transaction may be fraudulent" is not.
              </li>
              <li>
                It offers a hold rather than a block, because the customer is not the attacker and a
                flat refusal teaches people to route around their bank.
              </li>
              <li>
                It assumes the caller has already said the bank would try to stop them, so it gives
                the customer something the caller cannot explain away: time.
              </li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
