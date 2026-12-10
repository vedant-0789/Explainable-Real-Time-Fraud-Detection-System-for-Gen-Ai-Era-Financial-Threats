# AegisX — Plan

**Status:** draft for approval. No code will be written until this is approved.
**Working branch base:** `vedant`. **Repo:** Explainable-Real-Time-Fraud-Detection-System-for-Gen-Ai-Era-Financial-Threats.
**Open blanks:** deadline, team size (see §9).

---

## 1. What we are building, in one paragraph

In an authorised-push-payment (APP) scam — digital arrest, fake bank officer, cloned-voice family
emergency, fake investment — the victim makes the payment themselves, from their own device, with
their own credentials. Everything a payment-only fraud model looks at (device, credentials, session)
looks normal, because it *is* normal. The evidence of the scam sits in the phone call or chat that
happened in the minutes before. **AegisX** is a research prototype that fuses a *client-side*
scam-conversation signal with a *pre-authorisation* payment-risk model, decides an action by expected
cost rather than by a threshold, and explains itself to two different audiences. The conversation
never leaves the user's device; only a risk score and tactic labels do.

## 2. Audit of the current repo (what exists, what is wrong)

Read in full: `backend/{main,database,dataset_generator,train_model,shap_explainer,scam_call_detector}.py`,
`frontend/src/**`. ~3,000 lines, 4 commits, SQLite, no tests, no CI, no docs.

| # | Problem | Evidence | Verdict |
|---|---|---|---|
| 1 | Synthetic data is trivially separable | `dataset_generator.py`: legit amounts `lognormal(7.5,1.2)` clipped at 150k; fraud amounts `uniform(80k, 2M)`. Fraud `oldbalanceOrg = amount + U(0,50)`, so `is_balance_emptied` is 1 for ~every fraud and the amount ranges barely overlap. Fraud is also forced to only TRANSFER/CASH_OUT and only hours 23–5. | Any reported AUC on this is meaningless. This is almost certainly the source of the earlier "96% payment-only" result. **Delete and rebuild.** |
| 2 | Target leakage via post-transaction balances | `FEATURE_COLUMNS` includes `newbalanceOrig`, `newbalanceDest`, `error_balance_orig`, `error_balance_dest`, `is_balance_emptied`. These are *outcomes* of the transaction; they do not exist at authorisation time. | Hard leakage. **Remove the whole feature family**; add a test that fails if any post-event field reaches the model. |
| 3 | Auth / freeze / escalate are browser-only theatre | `LoginPage.jsx` + `App.jsx` state; backend has no users, no roles, no case table. | **Rebuild server-side** with real auth and real case state. |
| 4 | Frontend/API contract broken | Frontend reads `fraud_probability` and `verdict`; API returns `risk_score`, `risk_level`, `is_flagged`. Port is 8080 in the frontend vs uvicorn defaults elsewhere (`start.ps1`). | **Generate the TS client from the OpenAPI schema** so this cannot drift again. |
| 5 | Scam detector is keyword matching | `scam_call_detector.py`: `if 'otp' in transcript` → +0.45. So "Never share your OTP with anyone" — the bank's own genuine advice — scores HIGH. No Hindi/Hinglish/Marathi. | **Replace with a trained classifier**; keep the keyword rules only as a named baseline. The "never share your OTP" sentence goes into the test set as a hard negative. |
| 6 | No tests, CI, migrations, or model versioning | — | Added in phases 4/6. |

**Decision: rebuild, not patch.** Reused: the SHAP-to-sentence idea, the general FastAPI+React shape,
`start.ps1` convenience. Everything in the data/feature/model path is replaced.

## 3. Architecture

```
┌─ Client (browser / phone view) ─────────────┐
│ Conversation Shield                         │
│  transcript (mic or typed) → ONNX model     │   raw text NEVER leaves here
│  → {scam_score, tactic_labels[], t_last}    │
└──────────────────┬──────────────────────────┘
                   │  signed, score-only envelope
┌──────────────────▼──────────────────────────────────────────┐
│ FastAPI backend                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────────┐  │
│  │ feature      │  │ payment      │  │ fusion (time-     │  │
│  │ pipeline     │─▶│ model        │─▶│ aware decay)      │  │
│  │ (shared      │  │ (pre-auth    │  │                   │  │
│  │  train+serve)│  │  only)       │  └─────────┬─────────┘  │
│  └──────────────┘  └──────────────┘            │            │
│  ┌──────────────────────────────────────────────▼─────────┐ │
│  │ cost-sensitive policy → approve / verify / hold / block│ │
│  └──────────────────────────────┬─────────────────────────┘ │
│  ┌───────────────────────────────▼────────────────────────┐ │
│  │ explanations: SHAP + counterfactual (analyst)          │ │
│  │               pressure-breaking warning (customer)     │ │
│  └────────────────────────────────────────────────────────┘ │
│  auth/roles · audit log · cases · metrics · drift           │
└──────────────┬──────────────────────────────────────────────┘
               │
        PostgreSQL (Alembic)
```

### 3.1 The payment model — pre-authorisation features only

Allowed, because a bank knows them *before* it authorises:
account age, KYC tier; amount, and amount as a z-score of this customer's own history; payee
newness (first-ever transfer to this payee? payee age in the network? payee's recent inbound
fan-in); velocity (count/sum in last 1h/24h/7d); time-of-day vs this customer's normal; channel
and device (new device? new SIM? screen-share/accessibility service active? app reinstalled
recently?); session (time spent on the confirm screen, number of edits to the amount);
balance *before* the payment and amount-to-pre-balance ratio.

Forbidden (enforced by test): any `new*balance*`, any field whose value is only knowable after
settlement, the label, the scam ground truth, and the simulator's internal scenario id.

### 3.2 The conversation detector

- Task: given a rolling transcript window, output a scam score + multi-label tactics
  (`authority_impersonation`, `urgency`, `secrecy`, `credential_request`, `remote_access`,
  `safe_account_redirect`, `romance/investment_lure`, `threat_of_arrest`).
- Model: small multilingual transformer (candidates: `xlm-roberta-base`, `MuRIL` — MuRIL is trained
  on Indian languages including transliterated Hinglish, which matters here), distilled/quantised and
  exported to **ONNX** for in-browser inference via `onnxruntime-web`. Fallback if the browser
  budget is blown: a server endpoint that accepts *only* the already-computed score, plus a
  Python-side ONNX session for the experiments.
- Hard negatives are a first-class part of the dataset, not an afterthought: genuine bank
  anti-fraud advice ("never share your OTP"), real urgent family calls, legitimate collections and
  KYC calls, customer-support calls that genuinely ask to verify identity, news/awareness content
  about scams. If the model cannot separate scam-*talk* from talk-*about*-scams, it is not useful.

### 3.3 Fusion, time-aware

The payment carries, at authorisation time, a summary of recent conversation evidence:
`s_conv` (max/latest scam score in a window), `Δt` (minutes since that contact ended), tactic
one-hots, and contact count. Decay: evidence weight `w = exp(-Δt / τ)`, with τ fitted on a
validation split, not hand-picked. Fusion variants to compare: (a) feature-level — append
conversation features to the payment model; (b) late fusion — calibrate each score, combine with
logistic regression; (c) a small gated model that learns when to trust the conversation channel.
We report all three; the paper claims whichever is best *honestly*, including "no significant gain"
if that is the result.

### 3.4 Cost-sensitive policy

For each action `a ∈ {approve, verify, hold, block}` compute expected cost
`E[C(a)] = P(scam) · L_fraud(a) + (1 − P(scam)) · L_friction(a)`, where `L_fraud` is the money lost
if we take action `a` on a real scam (accounting for recovery probability during a cooling-off hold)
and `L_friction` is the customer cost of that action on a genuine payment. Pick `argmin`. The cost
matrix is a documented, editable assumption with a sensitivity analysis over it — this is a research
prototype, and the costs are where the real-world argument lives.

### 3.5 Explanations

- **Analyst:** SHAP waterfall over the fused model + a *counterfactual* computed by re-scoring with
  the conversation channel zeroed: "with the 14:02 call removed, this payment scores 0.11 → approve."
  Faithfulness is measured (deletion/insertion curves, and agreement between the stated
  counterfactual and an actual re-score), not asserted.
- **Customer:** a short warning in their language, written to break the scammer's script — name the
  tactic, state the one fact the scammer lied about (no real officer asks for an OTP / no court
  arrests over a call), and give one concrete action (hang up, call the number on your card). Drafted
  with guidance from published scam-prevention messaging research, cited in RELATED_WORK.

## 4. Data plan

**The honest position:** there is, as far as we currently know, no public dataset that pairs real
scam conversations with the resulting real payments. That pairing is the core of our claim, so it
will come from a simulator. **A simulator we build is the single biggest threat to this paper's
validity** — the earlier 96%-payment-only result is proof of how easily it goes wrong. Therefore:

1. Payment side anchored on real data: **PaySim** (Kaggle, CC BY-SA 4.0 — to verify) and
   **IEEE-CIS Fraud Detection** (Kaggle, competition licence — to verify; may be usable for
   pre-training/baselines only). Real marginal distributions, real class imbalance.
2. Text side anchored on real data: **UCI SMS Spam Collection**; plus any verifiable scam-call
   transcript or APP-scam corpus found during the literature review (searched in phase 1; if none
   exists, that is stated in the paper).
3. The simulator generates only the *linkage* — which customers get contacted, by which script,
   how long before the payment, and who complies — on top of marginals fitted to the real data.
   Every parameter is listed in `docs/SIMULATOR_ASSUMPTIONS.md` with its source or its "guess, no
   source" label.
4. Anti-cheat rules, each enforced by a test: scam payments are drawn from the *same* amount and
   time distributions as genuine large payments; a fraction of genuine customers also receive scam
   contact and do **not** pay (so conversation ≠ label); a fraction of scam victims have *no*
   observed conversation (channel the bank cannot see); no simulator-internal variable is a feature.
5. **Tripwire:** any payment-only PR-AUC above ~0.75 on this data triggers a leakage investigation
   before anything is reported. Scores near 1.0 are treated as bugs.
6. LLM paraphrase robustness set (RQ-d): scam scripts rewritten by an LLM, held out entirely from
   training.

**What you must download by hand** (I cannot accept Kaggle licences for you — click-by-click steps
will be in `docs/DATA.md`): PaySim, IEEE-CIS, UCI SMS Spam. I will add anything else the literature
review turns up.

## 5. Experiments

- Splits: **temporal** (train on early period, test on later), never random, for every result.
- Baselines: keyword rules (the current `scam_call_detector`, as a named baseline); logistic
  regression; random forest; XGBoost; LightGBM — each payment-only; text-only; late fusion; ours.
- Metrics: PR-AUC, recall at fixed FPR (0.1%, 0.5%, 1%), money saved (₹), false holds per 1,000
  customers, ECE/reliability curve, p50/p95 latency (browser + server), explanation faithfulness.
- 5+ seeds, 95% CIs, paired significance tests (bootstrap / Wilcoxon), Holm correction across the
  baseline family.
- Ablations: no conversation; no time decay; score-only vs full-text (RQ-c); partial observability
  sweep (RQ-b, 0–100% of conversations seen); paraphrase set (RQ-d); cost-matrix sensitivity.
- Every number in the paper is emitted by a script into `results/` — nothing typed by hand.

## 6. Product surfaces

Landing page · analyst console (live stream, alert queue, case view with SHAP waterfall, event
timeline, payee/mule graph, actions that really mutate backend state) · customer phone view
(UPI-style payment, warning, cooling-off) · **attack simulator** (one click replays digital-arrest or
voice-clone end to end — the demo centrepiece) · live call shield · model & research page reading
real metrics from `results/`.

Stack: React + **TypeScript** + Vite + Tailwind + Radix primitives; FastAPI + Pydantic + SQLAlchemy +
Alembic + PostgreSQL. No Redis or queue until a measurement demands one. `docs/DESIGN.md` and 2–3
visual directions come before any screen is built; calm financial-operations look, light+dark,
WCAG AA, keyboard-navigable, INR formatting.

## 7. Phases, deliverables, acceptance criteria

| Ph | Deliverable | Done when |
|----|-------------|-----------|
| **1** | `docs/PLAN.md` (this), `docs/RELATED_WORK.md`, `CLAUDE.md` | ≥25 entries, every one with a resolving link/DOI I have actually opened; explicit novelty statement against the closest 5; you have approved the plan |
| **2** | Data pipeline, simulator + assumptions doc, all baselines | Leakage test suite green; payment-only PR-AUC below the tripwire *or* investigated and explained; baselines reproducible from one command with fixed seeds |
| **3** | Fusion, policy, explanations, full experiment grid | `results/` regenerates end to end; CIs + significance tests present; RQ a–e each answered with a number, including answers that are unfavourable to us |
| **4** | FastAPI backend | Real auth + roles, Alembic migrations, audit log, redaction, OpenAPI-generated TS client, train/serve skew test green |
| **5** | Design system + all five surfaces | Screenshot of every screen, my own critique, fixes applied; a11y checks pass; attack simulator runs the full scenario live |
| **6** | Tests + hardening | Unit/API/Playwright green in GitHub Actions; load test with p95 reported; dependency + security scan clean or triaged |
| **7** | Deployment | Docker compose locally; one-command Windows setup; hosting options compared and one recommended; live URL, demo accounts, rollback note; "research prototype — does not protect real money" visible |
| **8** | Paper + pitch | IEEE LaTeX in `paper/`, every number from a script, every citation verified, conference shortlist with deadlines checked on official sites, AI-assistance disclosure, plagiarism check, guide's review |

Phases 1–4 are the must-finish core. 5 is the hackathon payload. 6–8 are the paper/deploy payload.

## 8. Risks

| Risk | Severity | What we do |
|------|----------|-----------|
| Simulator makes fusion look good by construction | **Critical** | §4 anti-cheat rules + tripwire; adversarial self-review each phase; honest "no gain" reporting |
| Fusion genuinely adds little once the simulator is hard | High | Then *that* is the finding, plus the privacy result (RQ-c) and the explanation result (RQ-e). The paper survives a negative result; a faked positive does not |
| No real paired dataset exists | High | State it as the central limitation; look hard for one in phase 1; use real marginals everywhere we can |
| Browser ONNX model too slow or too large | Medium | Distil + quantise; measure; documented server fallback |
| Hinglish/Marathi data scarcity | Medium | MuRIL; transliteration augmentation; if Marathi is not defensible, we drop it and say so |
| Scope is very large for a semester | High | Phase gates; 1–4 first; 5–8 cut from the back |
| User study ethics approval | Medium | Ask your guide about VIT Pune's requirement *now*, before phase 3 ends |
| Overclaiming in demos | Medium | "Research prototype" banner; no real-money language anywhere |

## 9. Two things I need from you

1. **Deadline** (and any intermediate review dates).
2. **Team size** — and who does what, if it is not just you.

