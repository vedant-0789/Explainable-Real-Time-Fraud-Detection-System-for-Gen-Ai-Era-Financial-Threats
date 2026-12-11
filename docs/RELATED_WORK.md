# Related work and data — AegisX

Every link below was opened and checked on 2026-12-10. Where a page did not state something
(licence, origin, size), it says "not stated" rather than a guess. Figures attributed to companies
are their own unaudited claims and are labelled as such.

---

## A. The closest prior art — read this section first

These five are what AegisX must be positioned against. Two of them are deployed products, which
matters more than any paper here.

### A1. Google Scam Detection (Phone by Google / Messages) — **deployed, closest to our client half**
On-device, real-time scam detection during live phone calls, powered by Gemini Nano on Pixel 9+ and
smaller on-device ML models on older devices. Warns the user mid-call (sound, vibration, on-screen)
when it spots known scam speech patterns. Google states call analysis stays on the phone and audio is
not recorded or sent off-device. Rolled out to India in late 2026. A separate "fake call detection"
feature verifies via an RCS handshake with the contact's device that you are not talking to a
deepfake.
- https://support.google.com/phoneapp/answer/15654065?hl=en (official)
- https://9to5google.com/2026/12/09/android-scam-detection-feedback/
- https://asiadaily.org/news/22125/ (India rollout)

**Correction (2026-12-11):** the official page states Scam Detection works **only on Google Pixel
devices** — Pixel 6+ in the US, Pixel 9+ in India and twelve other countries. Do not describe it as
shipping on Android generally.

**What this means for us:** on-device scam-conversation detection with a user warning is **not
novel**. It is a shipping consumer feature, albeit on one vendor's hardware. Any claim that we invented client-side scam detection
would be false. What Google does *not* do is pass that signal to the bank: the warning dies on the
handset, and the payment is authorised by a system that never learns the call happened.

### A2. Mastercard Consumer Fraud Risk (CFR) — **deployed, closest to our bank half**
Scores outbound account-to-account payments for APP-scam risk before the payment leaves, using
payment-network data pooled across banks (account and payee history, mule-account patterns). Launched
UK 2023 with TSB as an early adopter; Mastercard reported 11 UK banks by late 2024.
- https://www.mastercard.com/us/en/news-and-trends/press/2023/july/mastercard-leverages-its-ai-capabilities-to-fight-real-time-payment-scams.html
- https://www.mastercard.com/global/en/news-and-trends/press/2024/september/mastercard-expands-first-of-its-kind-ai-technology-to-help-banks-protect-more-consumers-from-scams-in-real-time.html
- Whitepaper: https://www.mastercard.com/content/dam/mccom/shared/news-and-trends/insights/2025/using-ai-and-collaboration-to-prevent-consumer-payment-scams/pdf/scam_risk_whitepaper_october-2023.pdf

**Claimed results, unaudited, company-reported:** a 20% increase in fraud detection at TSB over four
months, extrapolated by Mastercard to ~£97m/yr if matched across UK banks. The extrapolation is a
projection from one bank, not an observed outcome. Mastercard also links CFR to a 12% fall in UK APP
scam value (£389m → £341m) citing PSR data. **Do not cite these as evidence of method quality.**

**What this means for us:** payment-side APP-scam scoring is **not novel** either. But CFR is
payment-and-network-only. It cannot see the call. It is, precisely, the baseline our research
question is about.

### A3. Combating Phone Scams with LLM-based Detection: Where Do We Stand?
Gathers available public scam-call dialogue transcripts and tests LLM detectors. Key finding we must
respect: classifier performance **declined dramatically on newly generated samples**, i.e. detectors
degrade as scam language shifts — direct support for our RQ-d (LLM-paraphrase robustness).
- https://arxiv.org/pdf/2409.11643

### A4. "It Warned Me Just at the Right Moment": **Exploring** LLM-based Real-time Detection of Phone Scams
Real-time, on-call LLM scam detection with user-facing warnings, evaluated with users; Chinese-language
transcripts from public video platforms plus synthetic data. Closest academic work to the *warning*
half of our customer-facing explanation, and a source for warning-timing design.
- https://arxiv.org/pdf/2502.03964

### A5. "Model-agnostic explainable artificial intelligence methods in finance: a systematic review, recent developments, limitations, challenges and future directions" (Springer, *Artificial Intelligence Review*, **58(8)**, 2025)
Identifies LIME, SHAP and counterfactual explanations as the most widely adopted XAI techniques on
financial data. Establishes that SHAP-on-XGBoost for fraud is a **saturated, well-trodden area** — so
"we added SHAP to a fraud model" is not a contribution.
- https://link.springer.com/article/10.1007/s10462-025-11215-9

---

## B. Scam-call and scam-text detection

| Ref | What it is | Link |
|-----|-----------|------|
| B1 | Audio-based detection of Turkish phone scams (poster, IEEE S&P 2026). Public set of 100 YouTube-sourced calls (50 scam / 50 benign) with aligned audio + transcripts. Authors themselves warn the small size and low diversity **may inflate results**. | https://arxiv.org/html/2606.24523 · https://www.ieee-security.org/TC/SP2026/downloads/posters/sp2026posters-final95.pdf |
| B2 | LLM-based chain-of-response counter-scam system; phone subset built from 2,361 anonymised victim–police call transcripts. Public release **not confirmed**. | https://arxiv.org/pdf/2606.01475 |
| B3 | ML detection of mobile-money scam SMS in Ghana (NB / SVM / RF). Single-channel text, but relevant marginals for low-resource scam SMS. | https://arxiv.org/pdf/2610.40544 |
| B4 | **Applications of AI-Based Models for Online Fraud Detection and Analysis** (survey). **NOW PUBLISHED** in *Crime Science* 14(1), 2025, doi:10.1186/s40163-025-00248-8 — cite the journal version, not the preprint. The published author order and title differ from the arXiv copy. | https://doi.org/10.1186/s40163-025-00248-8 |
| B5 | BYU-PCCL scam-call-identification — in-development pipeline combining YouTube scam-call transcripts with the Switchboard corpus for legitimate calls. Code, not a dataset. | https://github.com/BYU-PCCL/scam-call-identification |

## C. Cross-channel fusion — the gap

An extended search found **no peer-reviewed paper** that fuses a conversation-channel scam signal into
a bank's payment-authorisation decision. What exists instead:

| Ref | What it is | Link |
|-----|-----------|------|
| C1 | US 11,763,310 B2 — reducing losses across multiple payment channels when fraud appears in one. Background argues banks manage fraud *per channel* and that cross-channel detection requires organising data *per customer*. A patent, not an evaluation. | https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11763310 |
| C2 | US 11,080,709 — same family. | https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11080709 |
| C3 | US 11,818,289 / 11,463,582 — detecting scam callers with a conversational agent + ML. Call channel only. | https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11818289 · https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11463582 |
| C4 | Multimodal scam detection projects fusing text + URL + image scores for SMS/social media. Student/OSS quality, not bank payments, no held-out evaluation worth citing. | https://github.com/priyankabudwant/multimodal-scam-detection · https://github.com/abhishek7ab/AI-BASED-MULTIMODAL-SCAM-DETECTION |

**Honest caveat:** "we found no paper" is a statement about a one-day search of web and arXiv, not a
systematic review of IEEE Xplore, ACM DL and Scopus. The paper must say exactly that.

## D. Explainable fraud detection

| Ref | What it is | Link |
|-----|-----------|------|
| D1 | Explainable AI-enhanced ensemble learning for mobile-money fraud — peer-reviewed, SHAP + ensemble on mobile money. **Correction: this is *Intelligent Decision Technologies* 19(1):52–67, published November 2024, not "SAGE 2025".** | https://doi.org/10.1177/18724981241289751 |
| D2 | Risk-aware AI models for financial fraud detection (IJIS, 2025) — pairs local SHAP with **counterfactual examples for analysts**; closest to our analyst explanation. | https://www.scirp.org/pdf/ijis_1680452.pdf |
| D3 | Leakage-controlled **chronological** evaluation of Shapley-guided ensembling for fraud — methodologically the most useful here: it is about not fooling yourself with random splits. **Cite v2 only: the author states v2 replaces v1's random-split evaluation and that the v1 results are WITHDRAWN.** Still a preprint under review. | https://arxiv.org/abs/2604.14231 |
| D4 | Explainable fraud detection with GNNExplainer and Shapley values. **Note:** despite the arXiv ID this is an NUS undergraduate dissertation, not a peer-reviewed 2025 paper. Cite with that caveat or not at all. | https://arxiv.org/pdf/2509.12262 |
| D5 | Integrated ML + XAI for financial statement fraud — corporate statements, not transactions; peripheral. **Correction: JRFM 19(1):13, published December 2025, not 2026.** | https://doi.org/10.3390/jrfm19010013 |

## E. Problem scale (India) — use the court-submitted figures only

Government figures submitted to the Supreme Court via I4C: digital-arrest complaints rose from
39,925 (2022) to 123,672 (2024) with ₹1,935 crore lost; 58,239 complaints and ₹1,211 crore in 2025;
21,928 complaints and ₹647+ crore in Jan–Aug 2026. The Home Ministry separately told the court 2026
losses were ~₹850 crore over under eleven months — **these two do not reconcile**, so the paper will
quote the I4C series and name the discrepancy. Roughly 46% of operations are reported to trace to
Cambodia, Myanmar and Laos.
- https://www.newsmobile.in/fraud-and-scam/digital-arrest-scams-cost-indians-over-%E2%82%B93000-crore-supreme-court-questions-banks-role/
- https://theopenpress.in/article/digital-arrest-scams-decline-victims-lose-rs-850-crore-2026
- https://www.orfonline.org/expert-speak/digital-arrest-scams-and-the-limits-of-domestic-enforcement

**Rejected sources:** figures of ₹22,495 crore (2025 digital arrest) and ₹52,976 crore (6-year cyber
fraud) appear only in blog/secondary coverage with inconsistent attribution (NHRC vs I4C) and a scope
~18× the official series. **Not cited.**

---

## F. Datasets — verified 2026-12-10

| Dataset | Size | Languages | Licence | Origin | Verdict |
|---|---|---|---|---|---|
| **UCI SMS Spam Collection** | 5,574 msgs | English (not stated on page; sample is English) | **CC BY 4.0** (stated) | **Real**: 425 spam manually extracted from Grumbletext; ham from NUS SMS Corpus (volunteers) | **USE.** The only genuinely real-world text we have. Source of real ham/hard negatives. |
| **sidzzz07/scamshield-dataset** | 85,680 rows (69.3k/8.19k/8.2k) | English, Hindi (Devanagari), romanized Hinglish | **MIT** | **Mixed**; `source_dataset` field shows Smishing_Dataset, UCI_SMS_Spam, Kaggle_Hindi_Merged, ysangam Hinglish, and `Synthetic_Tier_C` rows | **USE with the mix declared per row.** Must report metrics split by `source_dataset` so synthetic rows cannot inflate headline numbers. |
| **Nithingayakwad/Indian_Cyber_Scam_PhoneCall_Hinglish** | 10,000 | Hindi, English, Hinglish | **Apache-2.0** | **Not stated.** Card gives no collection method. Preview shows many near-identical sentences with varying metadata | **USE ONLY as weak augmentation**, never for headline metrics. Near-duplicates must be deduplicated or the test set is contaminated. |
| **Ridham115/indian-scam-sms-synthetic-audited** | 1,580 | Hinglish, en, hi + Roman ta/te/bn/mr code-mix | **CC BY 4.0** (+ Groq/Gemini provider terms) | **Explicitly synthetic**, LLM-written; audited by an AI, not humans; 1,350/1,580 rows `unreviewed`. Card itself says "Do not use it to estimate real-world accuracy" | **Code-mix robustness probe only.** Honour the card's warning. |
| **askulkarni/muril-scam-sms** (model, not data) | trained on 2,918 msgs | en/hi/hinglish | MIT | Training scams LLM-generated; test set 61 "placeholder" messages, author says not real | Useful as a **named prior baseline**; its 0.941 macro-F1 is on 61 placeholder messages and is **not** a meaningful number. |
| **Kaggle: Scam and Non-Scam Call Conversation** | not verified | English | not verified | Described as synthetically constructed, "based on true events" | Needs login; verify before use. https://www.kaggle.com/datasets/teeconnie/scam-and-non-scam-call-conversation-dataset |
| **PaySim** (Kaggle) | 6.3M rows | — | CC BY-SA 4.0 (to verify at download) | Agent-based simulation of mobile money | Payment-side marginals. Note: itself a simulator. |
| **IEEE-CIS Fraud Detection** (Kaggle) | ~590k | — | competition licence (to verify) | Real Vesta e-commerce | Real tabular fraud marginals; card-not-present, **not** APP, so transfer is limited. |

### The data verdict, stated plainly
1. **No public dataset pairs scam conversations with the resulting payments.** Confirmed by this search. That pairing is the core of the idea, so it must be simulated, and the simulator is the main validity threat.
2. **Almost every Indian/Hinglish scam-text resource is synthetic or LLM-generated.** Only UCI SMS Spam is real-collected. Any headline accuracy on the Indian-language sets measures how well we classify LLM output, not scammers.
3. Therefore: real-data metrics are reported on the real subsets only; synthetic subsets get their own separately labelled numbers; and the limitations section says this first, not last.

---

## G. Novelty statement

**Not novel, and we will not claim it:** on-device scam-call detection with a user warning (A1,
shipping); payment-side APP-scam risk scoring (A2, shipping); SHAP-on-XGBoost fraud explanation
(A5, saturated); scam-SMS text classification (B3, B5, F).

**The gap, stated precisely.** The on-device detector (A1) and the payment-authorisation model (A2)
exist, work, and **do not talk to each other**. The phone knows a stranger spent nine minutes
impersonating a police officer; sixty seconds later the bank sees a large transfer to a new payee and
has no way to know the call happened. The handset holds the evidence and cannot act on the payment;
the bank holds the payment and cannot see the evidence. Nobody has published what that broken link
is worth.

**AegisX's contribution, scoped to what we can actually defend:** the **privacy-preserving signal
handoff** between those two systems, and its measurement.
1. **A minimal-disclosure interface.** The phone sends only `{scam_score, tactic_labels, Δt}` — bounded, auditable, no transcript. We *quantify the privacy/utility exchange rate* (RQ-c): how much detection is lost by sending a score instead of text. Neither Google nor Mastercard has reason to publish this; it is the number a regulator or a bank's privacy office would actually ask for.
2. **Time-aware fusion under partial observability.** The bank sees *some* conversations, never all. We sweep observability 0→100% (RQ-b) and fit the evidence-decay constant τ rather than hand-picking it. "How much is this worth if only 30% of scam calls are detected?" is the deployment question, and it is unanswered.
3. **Cost-sensitive action, not a threshold.** approve / verify / cooling-off hold / block chosen by expected cost, with the cost matrix exposed as an explicit assumption and swept. APP scams are the case where the *hold* action matters most — money is recoverable for minutes, not days — and a hold is also the most expensive thing you can do to an innocent customer.
4. **A counterfactual the analyst can act on.** "With the 14:02 call removed this payment scores 0.11 → approve" is a causal statement about the fused channel, measured for faithfulness (RQ-e) against an actual re-score, not asserted.
5. **An honest hard simulator.** With anti-cheat constraints and a published leakage tripwire, released so others can break it. Given that no paired dataset exists, a *defensible* generator is itself a contribution — and the negative result it may produce is publishable.

**The sharper framing (one line):** *not* "we built another fraud detector with SHAP" — it is
**"what is a scam phone call worth to a payment authorisation decision, and what is the cheapest
privacy-respecting way to tell the bank about it?"**

**If fusion turns out to add little** on honest data, RQ-c (privacy exchange rate), RQ-b (partial
observability) and RQ-e (faithfulness) still stand, and "the handoff is worth less than expected,
here is why" is a legitimate finding. The paper is designed to survive a negative result.


---

## H. Verification pass, 2026-12-11

Every source that `paper/refs.bib` cites was re-checked against an authoritative machine-readable
record, not against a search-result summary:

- **arXiv** entries against the arXiv Atom API, which returns the canonical title, author order,
  submission date, `journal_ref` and DOI.
- **DOI** entries against doi.org content negotiation (`Accept: application/x-bibtex`), i.e. the
  publisher's own deposited Crossref metadata.
- **Web** entries by opening the page in a browser and reading it.

This is re-runnable rather than a claim: `python scripts/15_check_citations.py --online` re-fetches
every DOI and arXiv id and fails if a title no longer matches what `refs.bib` says.

**Six citation errors were found in this file and corrected above.** They are listed at the foot of
`paper/refs.bib`. The most consequential were B4 (the preprint has since been published, with a
different title and a different author order) and D3 (the author withdrew the v1 results, so citing
v1's numbers would have repeated a retracted finding).

**Two further corrections** that are not citation errors but affect the paper's framing: Google
Scam Detection is Pixel-only (A1), and `Nithingayakwad/Indian_Cyber_Scam_PhoneCall_Hinglish` (section
F) now returns **HTTP 401** and is no longer publicly resolvable. AegisX does not use that dataset,
so no result depends on it, but it can no longer be described as an available resource.

**Deliberately not cited:** PaySim, because AegisX does not use it anywhere and the original EMSS
2016 paper is not indexed in Crossref — rather than build an entry from memory, it is omitted. The
Indian digital-arrest loss figures (section E) are likewise uncited: the two official series do not
reconcile, and the primary I4C/MHA submission has not been located. News aggregation of a court
submission is not a citable primary source.
