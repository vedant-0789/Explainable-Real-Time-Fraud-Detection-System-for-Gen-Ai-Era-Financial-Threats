# Three-minute demo

**Before you start:** backend on :8000, frontend on :5173, signed in as
`admin@aegisx.demo` in a second tab. If you have run scenarios already, hit
**reset** first — the model aggregates conversations over 72 hours, so an
earlier run legitimately contaminates the next one.

Open on the **landing page**, dark theme, projector-friendly.

---

### 0:00 — The problem (25s)

> "In a scam payment, the victim presses send. Digital arrest, fake bank
> officer, a cloned voice saying your son is in hospital. The device is theirs,
> the session is genuine, the credentials are correct — so every signal a bank
> looks at says this is fine, because it *is* fine.
>
> The evidence was in the phone call four minutes earlier. The phone heard it.
> The bank never will."

### 0:25 — The detector runs on the phone (35s)

Go to **Call shield**. Click **Load a sample**.

> "This is a digital-arrest script. It scores 0.99 and names the tactics —
> impersonating authority, threatening arrest, demanding secrecy, redirecting
> payment.
>
> Open the network tab. Nothing was sent. The model is two megabytes of weights
> running in this browser tab, in about a millisecond."

**Delete a few words** so the score moves.

> "It rescored on every keystroke, still with no network traffic."

### 1:00 — Only four fields cross (20s)

Point at the envelope JSON.

> "This is everything the bank ever receives. A score, tactic labels, how long
> ago, how often. No transcript — and not as a promise: the endpoint has no
> transcript field and the database has no column for one. There is a test that
> sends one anyway and checks it is dropped."

### 1:20 — Watch an interception (50s)

Go to **Attack simulator**. Run **Digital arrest**.

> "Real scam script, real detector, real authorisation path. Watch the risk
> climb turn by turn as the tactics land."

When it finishes, point at the counterfactual.

> "0.999, blocked. And this line is the part a bank would actually ask for:
> *without that call this payment scores 0.595 and we would only have held it.*
> That is computed by re-scoring with the conversation removed, not asserted.
>
> Underneath: the expected rupee cost of each action. We don't pick a threshold;
> we pick the cheapest action once you price a false hold against a real loss."

### 2:10 — Now prove it isn't firing on everything (30s)

Run **Genuine family emergency (control)**.

> "A real relative, real urgency, asking for hospital money. 0.005 — approved.
>
> This scenario is in the demo on purpose. A demo that can only show the system
> catching things proves nothing. In fact an earlier version blocked this one,
> and that is how I found that my simulator had made conversation *recency* a
> giveaway."

### 2:40 — The honest part (20s)

Go to **Model & research**, scroll to the channel-transfer card.

> "The biggest limitation, measured rather than hidden: my detector scores 0.97
> on SMS and 0.65 on calls, catching 4 of 20 scam call turns. Every corpus I can
> licence is SMS; the headline scam is a phone call.
>
> So the conversation channel can raise a payment's risk but never lower it. If
> we couldn't read the call, we don't let that excuse the payment. Every number
> on this page is written by a script in the repo — nothing is hardcoded."

---

## If you have another minute

- **Alert queue** → a case → the **SHAP waterfall split by channel**: an analyst
  sees at a glance whether the payment or the conversation drove it.
- **Escalate** as analyst → **403**. Roles are enforced on the server.
- **Audit** → verify → chain valid. There is a test that tampers with a row and
  confirms it is detected.
- **Phone view** → the customer warning names the tactic and rebuts the specific
  lie: *"there is no such thing as a digital arrest."*

## If something breaks

Say what broke and move on. The error boundary keeps the rest of the app alive —
it exists because one undefined field blanked the whole page during development,
which is itself a reasonable thing to mention.

## Do not say

- "This detects fraud with 99% accuracy." It does not, and accuracy is the wrong
  metric at a 0.25% base rate.
- "This protects your money." It is a research prototype on simulated data.
- Anything about the simulator being realistic. It is a measurement instrument
  with documented assumptions.
