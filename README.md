# AegisX

**Privacy-preserving cross-channel scam interception.** A research prototype that
asks what a scam phone call is worth to a payment-authorisation decision, and
what the cheapest privacy-respecting way is to tell the bank about it.

> **This is a research prototype.** It is not connected to any bank, every
> customer and payment in it is simulated, and it does not protect real money.

---

## The problem

In an authorised push payment (APP) scam — digital arrest, a fake bank officer, a
cloned voice saying your son is in hospital — the victim presses send themselves.
The device is theirs, the session is genuine, the credentials are correct. Every
signal a bank's fraud model looks at is real, because it *is* real.

The evidence was in the phone call four minutes earlier. The handset heard it.
The bank never will.

## What is actually new here

On-device scam-call detection is not new: Google ships it on Android. Payment-side
APP scam scoring is not new either: Mastercard's Consumer Fraud Risk runs in UK
banks. **The gap is that they do not talk to each other**, and we could find no
peer-reviewed work measuring what that broken link is worth.

So this project measures three things:

- **RQ-b — partial observability.** No bank gets full handset coverage on day
  one. How much benefit survives at 10% or 25% adoption?
- **RQ-c — the privacy exchange rate.** What detection do you give up by sending
  a score and tactic labels instead of the words?
- **The cost of acting.** Not accuracy, but rupees saved against false holds per
  1,000 genuine customers.

## What crosses the boundary

The transcript stays on the device. The bank receives four things:

```json
{ "score": 0.94, "tactics": ["authority_impersonation", "secrecy"],
  "age_minutes": 4, "count_72h": 3 }
```

This is enforced structurally, not by policy: the endpoint has no transcript
field, and `conversations` has no column to store one. `tests/test_api_contract.py`
asserts both, and sends a transcript anyway to prove it is ignored.

---

## Honest findings

Running the product found more problems than building it did. These are the ones
that matter, and all of them are visible in the app under **Model & research**.

| Finding | Measurement |
| --- | --- |
| **Our fusion is not reliably better than gated fusion.** The gain over it is **+0.0049 PR-AUC, 95% CI −0.0057 to +0.0155, p = 0.37**. Feature-level fusion beats every other baseline at p < 0.0001 — including late fusion, at +0.0404 — but against a gate that weights the two channels it is within noise. | 5 seeds, paired bootstrap on identical test rows, Holm–Bonferroni corrected (`scripts/04_experiments.py`). |
| **Sending less to the bank costs almost nothing.** The minimal envelope — score, tactic labels, timing — reaches **0.7164** PR-AUC; disclosing every tactic in the window reaches **0.7147**, which is *lower*. The privacy-preserving design is not a sacrifice we are asking anyone to make. | RQ-c, 5 seeds. |
| **A reworded scam gets through. Every time.** Hand-written paraphrases that keep the coercive intent but change the vocabulary evade **4 of the 4** messages the model had caught, and the tactic rules fall from **11/12 to 2/12**. Both layers key on different surfaces, but both key on *surface*. | Evasion rate **100%**, mean score drop **0.334** (`scripts/13_paraphrase_robustness.py`). A lower bound: the paraphrases are hand-written, so an attacker optimising against the model with feedback would do better. |
| **The detector was trained on SMS; the headline scam is a call.** `"Please share your OTP"` scores **0.073**. `"Transfer your balance to this safe account"` scores **0.005**. | PR-AUC **0.97** on its own SMS fold, **0.65** on call turns. Catches 4 of 20. |
| **Public scam labels encode topic, not coercion.** ScamShield marks 19,439 telemarketing rows as scams and its `UPI Fraud` intent contains legitimate cashback marketing. We derived our own `coercion` label and discarded theirs. | Held-out probe of 70 hand-written hard negatives: false alarms cut 30% → 17% by weighted benign augmentation. |
| **Devanagari is under-detected**, so scams written in it are likelier to be missed. scikit-learn's tokeniser splits Devanagari at every vowel sign, leaving only character n-grams. | −0.081 vs English, 95% CI excludes zero. |
| **Our simulator twice handed the model a shortcut.** First conversation *presence* (14× lift), then conversation *recency*. | Both fixed; recency lift now 1.4×. Payment-only PR-AUC 0.31, well under the 0.75 tripwire. |

Because of the first row, **the conversation channel may raise a payment's risk
but never lower it**. A low score usually means our detector could not read the
call, not that the call was harmless. Offline metrics are reported *without* this
guard, so no published number is flattered by it.

### Guards against fooling ourselves

- **A leakage tripwire.** If a payment-only model exceeds PR-AUC 0.75, the build
  fails. An earlier simulator hit 0.83 because scam amounts were forced into every
  customer's top decile.
- **Negatives-only authoring.** Hand-written probe data is benign, so it can only
  make our numbers worse. The one exception is `scripts/10_channel_transfer.py`,
  which authors scam utterances *to demonstrate our own detector failing*.
- **Causal features only.** No post-settlement balances. `tests/test_features_causal.py`
  truncates the timeline and asserts surviving rows are unchanged.
- **Exact train/serve parity.** The browser runs the same model that was measured:
  27 TypeScript tests check it against fixtures generated by scikit-learn itself,
  and the pruning cost is **0.000000**.

---

## Run it locally

Requirements: Python 3.11+, Node 18+.

```powershell
git clone <repo-url>; cd Explainable-Real-Time-Fraud-Detection-System-for-Gen-Ai-Era-Financial-Threats
```

```powershell
python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000
```

In a second terminal:

```powershell
cd frontend; npm install; npm run dev
```

Then open <http://localhost:5173>. The API proxy is configured in one place
(`frontend/vite.config.ts`), deliberately — a port hardcoded in two files is how
the v0 prototype broke.

### Demo accounts

| Email | Role | Can |
| --- | --- | --- |
| `analyst@aegisx.demo` | analyst | hold, release, comment, give feedback |
| `admin@aegisx.demo` | admin | also block, escalate, read the audit log, reset the demo |

The password comes from `AEGISX_DEMO_PASSWORD`; locally it defaults to
`aegisx-demo-2026`. A deployment sets its own, so this value does not unlock it.
Roles are enforced **server-side** — the UI only hides buttons.

### With Docker

```powershell
docker compose up --build
```

---

## Reproducing the results

Every number in the app and the paper is written by these scripts into
`results/`. Nothing is hardcoded in the frontend; anything a script has not
produced is shown as missing.

```powershell
.\.venv\Scripts\python.exe scripts\01_fetch_data.py
```

| Script | Produces |
| --- | --- |
| `01_fetch_data.py` | UCI SMS Spam + ScamShield into `data/raw/` |
| `02_train_text.py` | coercion detector, 3 arms + weight sweep, browser export |
| `03_build_payments.py` | simulated payments, anti-cheat checks, **leakage tripwire** |
| `04_experiments.py` | 5 seeds × 10 models, CIs, Holm-corrected tests, RQ-b, RQ-c, policy |
| `05_train_production_model.py` | served model + model card |
| `08_export_parity_fixture.py` | browser/sklearn parity fixtures |
| `09_language_probe.py` | English vs Hinglish vs Devanagari minimal pairs |
| `10_channel_transfer.py` | SMS → call transfer gap |

Run `04` last and expect it to take roughly an hour.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

```powershell
cd frontend; npx vitest run
```

34 Python tests (causal features, redaction, API contract, audit tamper-evidence)
and 27 TypeScript tests (scikit-learn parity, analyzer edge cases).

## Layout

```
aegisx/        feature pipeline, simulator, models, policy, explanations
backend/app/   FastAPI: auth, payments, conversations, simulator, meta
frontend/src/  React + TS; detector/ runs the model in the browser
scripts/       everything that writes results/
docs/          PLAN, RELATED_WORK, DESIGN, MODEL_CARD, SIMULATOR_ASSUMPTIONS
legacy/        the v0 prototype, kept as a named baseline
```

## Documentation

- [`docs/PLAN.md`](docs/PLAN.md) — audit of the v0 prototype and the rebuild plan
- [`docs/RELATED_WORK.md`](docs/RELATED_WORK.md) — every entry link-checked
- [`docs/SIMULATOR_ASSUMPTIONS.md`](docs/SIMULATOR_ASSUMPTIONS.md) — every number, marked grounded or guessed
- [`docs/MODEL_CARD.md`](docs/MODEL_CARD.md) — intended use, limitations, ethics
- [`docs/DESIGN.md`](docs/DESIGN.md) — the three visual directions and why one was chosen
- [`CLAUDE.md`](CLAUDE.md) — decisions and commands

### Where the method does earn its place

Not everything here is negative, and the policy table is the part worth
defending. At the cost-sensitive operating point, feature fusion stops
**75.5%** of scam value while holding **2.07** genuine payments per thousand.
The payment-only XGBoost model stops **67.8%** while holding **8.90** — so
fusion stops more and causes roughly **a third** as much friction. That
combination, not the PR-AUC, is the argument for reading the conversation at
all: a fraud control that stops more and annoys fewer customers is the only
kind a bank will actually switch on.

RQ-b says the benefit degrades gracefully rather than collapsing: PR-AUC runs
**0.271** at zero handset coverage to **0.716** at full coverage, passing
**0.379** at 25%. No bank gets full coverage on day one, so the slope matters
more than the ceiling.

## What this means for the claim

The conversation channel is worth having, and the numbers say so: against the
scam scripts that are actually circulating it adds real signal over a
payment-only model. But it is a **lexical** detector, and the paraphrase result
above says plainly that it will not survive an attacker who adapts. Nothing in
this repository should be read as a defence against an adaptive adversary.

That is the strongest argument for two design choices that might otherwise look
like over-engineering:

- **The evidence guard.** A conversation we cannot read falls back to the
  payment decision rather than excusing the payment. A detector that can be
  evaded must fail towards the payment signal, never away from it.
- **Cost-sensitive actions rather than a block/allow switch.** When the
  conversation signal is unreliable, a cooling-off hold is recoverable and a
  wrongful block is not.

It is also the clearest direction for future work: detecting coercion reliably
needs features that a paraphrase cannot move — turn-taking, call duration,
who initiated, how the request escalates — not better word lists.

## Known open issues

These are unresolved, not hidden. Each is reproducible with a script in the
repository.

- **End-to-end latency grows with the size of the payments table.** p50 is
  about 50 ms on a fresh database, 93 ms at roughly 900 payments and 176 ms at
  1,872. Adding a composite `(customer_id, created_at)` index reduced the
  growth but did not remove it, so the remaining cost is somewhere other than
  the payment-history lookup; SHAP and the payee-network query are the untested
  suspects. Never quote a single latency figure for this system without saying
  how many rows were in the table. (`scripts/14_load_test.py`)
- **Throughput does not improve with concurrency.** One uvicorn worker and
  SQLite's single writer, so roughly 4–19 requests per second regardless. WAL
  stopped it returning 500s under load; it did not make it concurrent. Postgres
  is the real fix and was cut from scope deliberately.
- **`scripts/06_policy.py` and `scripts/07_faithfulness.py` were never
  written.** The cost sensitivity sweep and the RQ-e faithfulness check are not
  done. The research page lists them as not produced rather than filling the
  space with placeholder numbers.

## Limitations

No public dataset pairs scam conversations with the payments they cause, so the
link between the two is simulated — and we generate the very thing we measure.
The anti-cheat checks constrain how easy we can accidentally make the task; they
cannot make it real. No user study was run, so the warning wording is reasoned
from how these scams work rather than tested on the people it is for. An
LLM-paraphrased scam script that avoids our vocabulary is the obvious attack and
we have not measured it.

TY project (semester 1), VIT Pune.
