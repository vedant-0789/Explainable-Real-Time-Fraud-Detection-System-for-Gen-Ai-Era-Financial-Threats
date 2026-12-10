# Pitch deck — 10 slides

Speaker notes are what you say; the slide holds only the headline and the
figure. Every number is in `results/` — open the app if challenged.

---

### 1. Title
**AegisX — the phone heard the scam. The bank never will.**
Privacy-preserving cross-channel scam interception · research prototype · VIT Pune

---

### 2. The problem
**In a scam payment, the victim presses send.**

> Digital arrest. Fake bank officer. A cloned voice saying your son is in
> hospital. The device is theirs, the session is genuine, the credentials are
> correct. Every signal a fraud model inspects is real — because it is.

---

### 3. Why existing defences miss it
| Where | What it sees | Why it fails |
| --- | --- | --- |
| Handset | the coercion | cannot stop a payment |
| Bank | the payment | sees nothing wrong |

> Google ships on-device scam detection. Mastercard scores APP scams at the bank.
> Neither is new. **They do not talk to each other.**

---

### 4. The idea
**Carry the signal, not the conversation.**

```json
{ "score": 0.94, "tactics": ["authority_impersonation","secrecy"],
  "age_minutes": 4, "count_72h": 3 }
```

> That is the entire disclosure. Not a policy — the endpoint has no transcript
> field and the table has no column for one.

---

### 5. How it decides
**Cost, not a threshold.**

E[C(a)] = P(scam)·loss(a) + (1−P)·friction(a) → argmin over approve / verify / hold / block

> A ₹900 payment and a ₹4,20,000 payment at the same probability deserve
> different actions. And we hold rather than block — the customer is not the
> attacker, and time is the one thing the scammer cannot afford to give them.

---

### 6. It works
*(fill from `results/experiments.json` — payment-only vs fusion PR-AUC, 5 seeds,
95% CIs, Holm-corrected)*

> Measured on identical data across five seeds with paired significance tests.

---

### 7. The research questions that matter for deployment
- **RQ-b** — benefit at 10% / 25% handset coverage, because no bank gets 100%
- **RQ-c** — what detection you lose by sending a score instead of the words

> If the privacy cost is small, privacy stops being a trade-off and becomes the
> obvious design.

---

### 8. What we got wrong, and found
| Bug | How it showed up |
| --- | --- |
| Conversation *presence* was a label proxy | 14× lift |
| Conversation *recency* was too | blocked a genuine family transfer |
| Amounts gave the answer away | tripwire fired at 0.83 |

> We built a tripwire that fails the build if a payment-only model exceeds 0.75.
> It caught us. Twice more, the product caught us.

---

### 9. The limitation we lead with
**Our detector was trained on SMS. The headline scam is a phone call.**

PR-AUC **0.97** on SMS · **0.65** on calls · catches **4 of 20** scam call turns

> So the conversation channel may raise risk but never lower it. If we could not
> read the call, we do not let that excuse the payment.

---

### 10. Ask
**What we need:** real scam-call transcripts under consent, and a user study.
**What we will not claim:** that this protects real money today.

> Everything is reproducible from the repository, and every number on the
> research page is written by a script in it.
