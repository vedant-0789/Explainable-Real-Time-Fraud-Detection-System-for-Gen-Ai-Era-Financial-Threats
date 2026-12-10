# Likely questions, and honest answers

Answer in your own words. Where a number appears, it is in `results/` and you can
open it in front of them. **If you do not know, say so** — this project's main
asset is that its weak points are measured rather than hidden, and that only
works if you say them first.

---

## On novelty

**1. What is actually new? Google already detects scam calls.**
Correct, and Mastercard already scores APP scams on the payment side. Neither is
new and I do not claim either. What nobody has published is what happens when
the two talk — how much the conversation signal is worth at the moment of
authorisation, and the cheapest privacy-respecting way to carry it across. That
is what I measure.

**2. Isn't this just adding a feature to a fraud model?**
Mechanically yes. The research content is in the three questions around it:
how much benefit survives partial handset coverage (RQ-b), what detection you
give up by sending a score instead of words (RQ-c), and whether acting on it
saves money once you price false holds.

**3. Why would a bank not just ask for the transcript?**
Because they cannot get it. Call content is the most sensitive data a person
produces; under the DPDP Act collecting it needs purpose limitation and consent
most customers will refuse. A design that only works with transcripts does not
deploy. That is why the privacy cost is a research question and not a footnote.

## On the data — expect the hardest questions here

**4. Your scam-payment data is simulated. Why should I believe any of it?**
You should not believe the absolute numbers, and I do not report them as
predictions. No public dataset pairs scam conversations with the payments they
caused — I checked. So I generate the link, which means I generate the thing I
am measuring. What I can defend is the *relative* comparison between models on
identical data, and the anti-cheat machinery that constrains how easy I can
accidentally make it.

**5. What stops you from tuning the simulator until fusion wins?**
A tripwire: if a payment-only model exceeds PR-AUC 0.75, the build fails. It
fired at 0.832 — I had forced scam amounts into every customer's top decile, so
the amount alone gave the answer away. Every parameter is in
`docs/SIMULATOR_ASSUMPTIONS.md` marked grounded or guessed, with notes recording
what was changed and why.

**6. Your simulator had bugs. Doesn't that invalidate the results?**
It had three that I found and two that the product found. Conversation
*presence* was a 14× label proxy; conversation *recency* was another. Both are
fixed and measured — recency lift is now 1.4×. I would rather show you a log of
artefacts I caught than claim there were none. The honest position is that there
may be a fourth I have not found.

**7. Why did you reject the dataset's own labels?**
ScamShield marks 19,439 telemarketing messages as scams, its `UPI Fraud` intent
contains legitimate cashback marketing, and `head1_social_engineering` is
identical across all 69,286 rows. Training on that teaches "is this message
promotional", not "is someone being coerced". I derived a `coercion` label
instead. It made my numbers worse.

**8. Isn't hand-writing test data cheating?**
It would be if I wrote positives. I author **negatives only** — genuine bank
advice, real family emergencies, scam-awareness posts — so hand-written data can
only make my results worse. The single exception is the channel-transfer probe,
where I author scam utterances specifically to demonstrate my own detector
failing on them.

## On the models

**9. Your detector scores 0.97. Isn't that suspiciously high?**
It is, and it is misleading. On 70 held-out hard negatives it false-alarms on
about one in six, and on scam *call* turns its PR-AUC falls to 0.65. The 0.97 is
in-distribution on SMS and does not describe deployment. That gap is the most
important result in the project.

**10. What is the single biggest weakness?**
Every corpus I could licence is SMS and chat, but the headline scam — digital
arrest — is a phone call. My detector catches 4 of 20 scam call turns.
"Please share your OTP so I can verify" scores 0.073.

**11. Then why does the system still stop those scams?**
Two reasons. The hand-written tactic rules do not share the blind spot, and the
conversation channel may raise risk but never lower it — so a call the detector
cannot read falls back to the payment-only decision rather than excusing it.

**12. Isn't that guard just a hack to make the demo work?**
It is a design decision with a measurement behind it and a provable direction of
effect. Since the guarded score is never below the model's own, it can only add
friction — it cannot invent recall. And every offline number I report is computed
without it, so nothing I publish is flattered by it.

**13. Why XGBoost and not deep learning?**
40 tabular features and a few hundred thousand rows is where gradient boosting
wins. A transformer would need more data than I have and would make SHAP slower
and the latency budget harder, for no measured gain. I report logistic
regression and random forest too.

**14. Why TF-IDF and not BERT for the text?**
It has to run in the browser on the victim's phone, which is the whole privacy
argument. 2 MB of weights and 1.4 ms per score does that; a transformer does
not. I pay for it in the SMS→call transfer gap, and I report that cost.

**15. Why is there no ONNX model, as your plan said?**
`skl2onnx` does not support scikit-learn 1.10 — it fails on import. I exported
the linear weights as JSON and reimplemented inference in TypeScript instead.
It is smaller, exactly reproducible, and verified against scikit-learn by 27
tests. The deviation is deliberate and recorded.

## On evaluation

**16. Why PR-AUC and not accuracy?**
Scams are about 0.25% of payments here. A model that approves everything scores
99.75% accurate and catches nothing. PR-AUC and recall at a fixed false-positive
rate are the metrics that can tell those two apart.

**17. How do you know the gain is not noise?**
Five seeds, temporal splits, 95% bootstrap CIs, and a paired bootstrap on
identical test rows with Holm–Bonferroni correction across comparisons. That
establishes the gain is not sampling noise. It does not establish that the
simulated link resembles a real one.

**18. Why a temporal split?**
A random split lets the model learn from a customer's future to predict their
past. Fraud models are deployed forward in time, so the evaluation has to be.

**19. What is the money figure based on?**
Approve-everything as the baseline, at a base rate I state and re-prior to —
the simulator over-samples victims so there are enough positives to measure, so
quoting rupees at that rate would be dishonest. It is a relative comparison, not
a forecast.

**20. What is a false hold and why do you report it?**
A genuine customer stopped from paying. Reported per 1,000 genuine customers
because it is the real cost of the system and the number a bank would actually
negotiate over. A model that catches everything by holding everyone is useless.

## On the engineering

**21. How do you prevent train/serve skew?**
There is one feature pipeline, `aegisx/features.py`, imported by both the
training scripts and the server. For the browser detector there are 27 tests
against fixtures generated by scikit-learn itself; pruning cost is 0.000000.

**22. How do you know there is no label leakage?**
`assert_no_leakage()` rejects forbidden feature names, and
`tests/test_features_causal.py` truncates the timeline and asserts surviving
rows are unchanged — if any feature peeked at the future, that test fails.

**23. Is the privacy claim real or just a policy?**
Structural. The endpoint has no transcript field and the table has no column for
one. A test posts a transcript and asserts the server reports
`transcript_received: false`.

**24. Your audit log says tamper-evident, not tamper-proof. Why?**
Each entry hashes the previous one, so editing a row breaks the chain and
`/api/audit/verify` reports it. Anyone with database access could rewrite the
whole chain. Calling that tamper-proof would be a lie; you would need an
append-only store or external anchoring.

**25. What are the production gaps?**
SQLite rather than Postgres, and a rate limiter that keeps counters in process
so multiple replicas would multiply the effective limit. Both are scope cuts for
a 34-hour build and both are documented where they occur.

## On ethics and deployment

**26. What happens when it is wrong?**
A false hold inconveniences someone who needed to pay, and that is why the
default is a hold rather than a block, why analysts can release in one click,
and why false holds per 1,000 is a headline metric rather than a footnote.

**27. Could this be used for surveillance?**
The design is the answer: the bank receives a score, labels and timing, never
content. But a score computed on a device can be lossy-reconstructed into
categories, and the tactic labels do reveal something about the conversation.
That is a real residual disclosure and I say so in the model card.

**28. Does it work for people who do not speak English?**
Partly, and unevenly. Hinglish shows no reliable penalty, but Devanagari scores
reliably lower, so a scam written in Devanagari is more likely to be missed —
scikit-learn's tokeniser splits Devanagari at every vowel sign. Under-detection
in a language is a safety gap, not a cosmetic one.

**29. Who did you test the warning wording on?**
Nobody. There was no user study. The wording is reasoned from how these scams
work — name the tactic, rebut the specific lie, offer time rather than a refusal
— but it is untested on the people it is for. That is the first thing I would do
next.

**30. What would you do with another month?**
Measure RQ-d, LLM-paraphrased scam scripts, which is the obvious attack on a
TF-IDF detector. Collect even a small set of real scam call transcripts under
consent, because the SMS→call gap is my biggest limitation. Run the user study.
Then re-examine whether the fusion gain survives any of it.

---

### 31. "An attacker just rephrases the message and your detector is useless. Isn't it?"

**Largely, yes — and we measured it rather than waiting to be asked.**

`scripts/13_paraphrase_robustness.py` takes 12 scam messages and rewrites each
one by hand, keeping the coercive intent and changing the wording. Of the 4 the
model caught at threshold 0.5, it caught **0** after rewriting: a 100% evasion
rate, mean score drop 0.334. The hand-written tactic rules do no better, falling
from 11/12 to 2/12.

Say this plainly before explaining it. The result is in the app under **Model &
research**, labelled as the most damaging result in the project.

Then make three points:

1. **It is a lower bound, not a worst case.** The paraphrases are hand-written
   with no feedback from the model. A real attacker optimising against a known
   model would do better. We say so in the output file itself.
2. **The architecture already assumes this.** The evidence guard exists because
   a conversation detector can be evaded: a conversation we cannot read falls
   back to the payment decision rather than excusing the payment. The system
   degrades to payment-only, which is exactly what a bank has today — it does
   not degrade to worse than today. Demonstrate this live: the phone view's
   warning fires on a script the learned model scores 0.076.
3. **It bounds the contribution honestly.** The conversation channel helps
   against scripts that look like the ones circulating. That is a real
   population — most victims are hit with a script the caller did not write —
   but it is not the adaptive adversary, and we do not claim it is.

**What would fix it:** features a paraphrase cannot move. Turn-taking, call
duration, who initiated the call, whether the request escalates after
resistance. All behavioural, none lexical. That is the honest next project, and
it is written up as future work rather than claimed as done.

**The trap to avoid:** do not argue that 100% evasion is acceptable because the
sample is small. Twelve pairs is a small sample, and that is a fair criticism of
the *precision* of the estimate — but the direction is not in doubt, and
hedging here reads as evasion.
