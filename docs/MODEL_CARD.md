# Model card -- AegisX fused scam-payment risk model

**Version** 0.1.0 · **Git** `3e4f1c3` · **Created** 2026-12-10T19:14:16Z

> **RESEARCH PROTOTYPE.** This model must not be used to authorise or block real money.

## Intended use
RESEARCH PROTOTYPE ONLY. Scores a pre-authorisation payment for authorised-push-payment scam risk, using payment behaviour plus a privacy-preserving conversation envelope. It must not be used to authorise or block real money.

## Out of scope
- card-not-present or merchant fraud (different mechanism entirely)
- any population other than the simulated one
- deciding on a customer without human review

## Algorithm
XGBoost gradient boosting, 600 trees, depth 5

## Training data
Simulated. No public dataset pairs scam conversations with the resulting payments. Conversation risk scores are real outputs of the trained text detector on real corpus text; the LINKAGE between conversation and payment is simulated. See docs/SIMULATOR_ASSUMPTIONS.md.

## Evaluation

Protocol: temporal 60/20/20; trained on train+val, scored once on test

| metric | value |
|---|---|
| pr_auc | 0.7563 |
| roc_auc | 0.9954 |
| base_rate | 0.0024 |
| recall_at_fpr_0.001 | 0.7273 |
| recall_at_fpr_0.01 | 0.8342 |
| ece | 0.0070 |
| PR-AUC 95% CI | 0.6985 – 0.8071 |
| test rows / scams | 78,506 / 187 |
| latency p50 / p95 (ms) | 2.178 / 2.354 |

## Known limitations
- Trained on simulated linkage; absolute numbers do not transfer to a real bank.
- The conversation detector is a linear n-gram model on SMS-style text, evaluated on corpora that are partly LLM-generated.
- The text detector still false-alarms on ~14% of author-written hard negatives.
- Tactic labels come from hand-written rules, not from learned ground truth.
- Cost matrix in aegisx/policy.py is entirely assumed.

## Ethical notes
- Older customers are modelled as more susceptible; the model must never use age as a feature, and it does not.
- A hold on a genuine payment is a real harm. False holds per 1,000 genuine customers is reported alongside every recall figure.

## Simulator assumptions

See [SIMULATOR_ASSUMPTIONS.md](SIMULATOR_ASSUMPTIONS.md) for the basis of each.

