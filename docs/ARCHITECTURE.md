# Architecture

```
┌────────────────────────── THE HANDSET (nothing leaves) ──────────────────────┐
│                                                                              │
│  call / SMS / chat                                                           │
│        │                                                                     │
│        ▼                                                                     │
│  ┌──────────────────┐     TF-IDF word(1,2) + char_wb(3,5) -> logistic        │
│  │ coercion         │     40,000 features, 2.0 MB (0.6 MB gzipped)           │
│  │ detector  (.ts)  │     runs in the browser, ~1.4 ms                       │
│  └────────┬─────────┘     frontend/src/detector/tfidf.ts                     │
│           │                                                                  │
│  ┌────────▼─────────┐     regex rules, 8 tactics, generated from Python      │
│  │ tactic tagger    │     so the two languages cannot drift                  │
│  └────────┬─────────┘                                                        │
│           │                                                                  │
│      transcript ──X──  never transmitted, never stored, no column for it     │
└───────────┼──────────────────────────────────────────────────────────────────┘
            │
            │  THE ENVELOPE — the entire disclosure
            │  { score, tactics[], age_minutes, count_72h }
            ▼
┌────────────────────────── THE BANK ──────────────────────────────────────────┐
│                                                                              │
│  POST /api/conversations/envelope ──► conversations (no transcript column)   │
│                                                                              │
│  POST /api/payments/authorise                                                │
│        │                                                                     │
│        ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐             │
│  │ aegisx/features.py — ONE pipeline for training and serving   │            │
│  │   26 pre-authorisation payment features                      │            │
│  │   14 conversation features, incl. exp(-dt/tau) decay         │            │
│  │   assert_no_leakage(): nothing knowable only after the fact  │            │
│  └───────────────────────────┬─────────────────────────────────┘             │
│                              ▼                                               │
│                    feature-level fusion (XGBoost)                            │
│                              │                                               │
│                              ▼                                               │
│              ┌───────────────────────────────┐                               │
│              │ evidence guard                │  conversation may RAISE risk  │
│              │ p = max(p_model, p_no_conv)   │  but never lower it           │
│              └───────────────┬───────────────┘                               │
│                              ▼                                               │
│  ┌─────────────────────────────────────────────────────────────┐             │
│  │ aegisx/policy.py — cost-sensitive, not threshold-based       │            │
│  │   E[C(a)] = P(scam)*loss(a) + (1-P)*friction(a)              │            │
│  │   argmin over approve / verify / hold / block                │            │
│  └───────────────────────────┬─────────────────────────────────┘             │
│                              │                                               │
│         ┌────────────────────┴────────────────────┐                          │
│         ▼                                         ▼                          │
│  ANALYST                                   CUSTOMER                          │
│  SHAP split by channel                     named tactic + its rebuttal       │
│  counterfactual (re-scored, not asserted)  in their own language             │
│  payee fan-in graph                        a hold, not a refusal             │
│         │                                                                    │
│         ▼                                                                    │
│  case actions ──► hash-chained audit log (SHA-256 over prev ‖ payload)       │
│  analyst labels ──► stored for retraining                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

## Why these choices

**One feature pipeline.** `aegisx/features.py` is imported by the training
scripts and by `backend/app/scoring.py`. Train/serve skew cannot be prevented by
discipline; it has to be prevented by there being only one implementation.

**The envelope is a schema, not a promise.** A privacy policy can be revised in
a sprint. A database with no column for transcripts cannot quietly start storing
them, and `tests/test_api_contract.py` sends a transcript to prove it is dropped.

**Cost, not a threshold.** A ₹900 payment and a ₹4,20,000 payment at the same
probability deserve different actions. The policy compares the expected rupee
cost of each action, so the threshold falls out of the economics instead of
being chosen to make a chart look good.

**A hold, not a block.** The customer is not the attacker. A cooling-off hold
gives them the one thing the scammer cannot afford to give them — time — while a
flat refusal teaches people to route around their bank.

**The guard is asymmetric on purpose.** See `docs/MODEL_CARD.md`: our detector
catches 4 of 20 scam call turns, so a low conversation score mostly means we
could not read the call.
