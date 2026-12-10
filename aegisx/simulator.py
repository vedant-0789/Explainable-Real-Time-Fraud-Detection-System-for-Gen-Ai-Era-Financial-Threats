"""The AegisX payment + conversation simulator.

READ THIS BEFORE TRUSTING ANY NUMBER PRODUCED FROM IT
-----------------------------------------------------
No public dataset pairs scam conversations with the payments they cause, and
that pairing is the whole question AegisX asks. So it is simulated, and the
simulator is the single largest threat to the validity of every result here.

An earlier prototype of this project reported ~96% scam recall from payment
features alone. That was not a good model; it was a generator whose fraud rows
were drawn from a disjoint amount range with their balances zeroed. This file is
written to make that failure impossible, by construction and by test.

THE ANTI-CHEAT CONSTRAINTS (each one has a test in tests/test_simulator.py)
  C1 Scam payment amounts are drawn from the SAME per-customer distribution as
     that customer's own legitimate LARGE payments. Amount alone cannot separate
     the classes. Verified by a two-sample test on the generated data.
  C2 Scam payments go to NEW payees -- and so do a large share of legitimate
     payments (rent, fees, a car, a hospital). Payee novelty is informative but
     far from decisive.
  C3 Many customers who receive scam contact DO NOT pay. Conversation presence
     is therefore not the label. Compliance depends on customer susceptibility,
     never on the payment's own features.
  C4 A share of victims have NO observed conversation at all -- the contact came
     through a channel the handset detector never saw (a landline, an in-person
     visit, a platform without the shield). This is the partial-observability
     regime the paper sweeps.
  C5 Benign customers also hold conversations that the detector scores, and it
     scores some of them high -- using the REAL measured detector, not an
     assumed noise model. False conversation evidence enters the bank exactly as
     it would in deployment.
  C6 No simulator-internal variable (scenario id, susceptibility, compliance
     draw, is_victim) is ever exposed as a feature. Enforced by
     aegisx.features.assert_no_leakage.
  C7 Every feature is knowable BEFORE authorisation. No post-settlement balance,
     no outcome, no future velocity.

WHAT IS ASSUMED, AND HOW WELL FOUNDED IT IS
  Grounded in published sources (docs/RELATED_WORK.md section E):
    - the APP-scam families and their tactic mixes (digital arrest, fake KYC,
      courier, e-challan, utility, job/task, investment);
    - that older customers are over-represented among victims;
    - that scammers push for speed and secrecy.
  Fitted to real data:
    - conversation risk scores are produced by running the REAL trained
      detector over REAL corpus texts (coercive texts for scam contacts, benign
      texts for ambient conversation). Nothing about the score distribution is
      invented.
  GUESSED, with no source. These are the numbers to attack in a viva:
    - compliance rate by age band and by script strength;
    - the fraction of scam contacts that the handset observes;
    - the ratio of legitimate large payments to new payees;
    - device-change and screen-share base rates.
  All of them are module-level constants below, named, and swept in
  scripts/05_sensitivity.py.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from aegisx.tactics import TACTICS

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# ASSUMPTIONS -- every guessed number lives here, nowhere else.
# ---------------------------------------------------------------------------

ASSUMPTIONS: dict[str, dict] = {
    "n_customers": {"value": 10000, "basis": "chosen so the test fold holds enough scam payments for a stable PR-AUC while the ambient-conversation volume stays tractable"},
    "days": {"value": 90, "basis": "long enough for a 60/20/20 temporal split"},
    "age_bands": {
        "value": {"18-30": 0.28, "31-45": 0.32, "46-60": 0.22, "60+": 0.18},
        "basis": "GUESS, loosely shaped like an urban Indian banking population",
    },
    "susceptibility_by_age": {
        "value": {"18-30": 0.09, "31-45": 0.12, "46-60": 0.22, "60+": 0.36},
        "basis": "GUESS, AND ALMOST CERTAINLY TOO HIGH for the general "
                 "population. This is deliberate case-control over-sampling: we "
                 "need enough scam payments in the test fold to estimate PR-AUC "
                 "at all. Ranking metrics are unaffected by the base rate, but "
                 "the MONEY figures are not, so scripts/06_policy.py re-weights "
                 "to a stated real-world base rate before quoting rupees. "
                 "Direction (older = more susceptible) follows reporting on "
                 "digital-arrest victims; the magnitudes have no source.",
    },
    "scam_contact_rate": {
        "value": 0.45,
        "basis": "GUESS. Share of customers who receive at least one scam "
                 "contact in the window. Deliberately high so the negative "
                 "class contains plenty of contacted-but-did-not-pay people (C3).",
    },
    "conversation_observed_rate": {
        "value": 0.65,
        "basis": "GUESS. Share of scam contacts the handset shield sees at all "
                 "(C4). Swept 0.0-1.0 in the partial-observability experiment.",
    },
    "ambient_conversations_per_day": {
        "value": 1.4,
        "basis": "GUESS. Median benign scored conversations PER CUSTOMER PER DAY "
                 "(calls, SMS, chats the shield sees). "
                 "CORRECTED on 2026-12-10, and this was the most dangerous bug "
                 "in the simulator. An earlier version gave each customer only "
                 "1-3 benign conversations across the whole 90-day window, so "
                 "only 4.5% of legitimate payments had ANY conversation in the "
                 "preceding 72 hours while 66% of scam payments did. The mere "
                 "PRESENCE of a conversation then carried a 14x lift, and the "
                 "fusion model learned presence instead of risk -- it blocked a "
                 "genuine family emergency whose conversation scored 0.18. Real "
                 "people hold conversations constantly, so presence must be "
                 "near-universal and the model must earn its lift from the "
                 "SCORE. Found by the benign_control demo scenario.",
    },
    "balance_log_offset_mu": {
        "value": 1.6,
        "basis": "GUESSED. A customer's balance is exp(log_amt_mu + N(1.6, 0.7)), "
                 "i.e. a median balance about 5x their typical payment. Was an "
                 "undocumented constant until a serving bug made it matter: the "
                 "hand-written demo customers had been given lakh-scale balances, "
                 "285x their typical payment, which is nowhere in this "
                 "distribution, so the served model was extrapolating and "
                 "returned ~0.98 for every demo payment. The demo seed now "
                 "derives balances from this same rule. The 5x multiplier itself "
                 "is on the low side for a real savings account and is listed "
                 "here as a limitation rather than quietly retuned -- changing it "
                 "would shift every reported number with no evidence behind the "
                 "new value.",
    },
    "legit_conversation_prompted_rate": {
        "value": 0.22,
        "basis": "GUESSED. Share of LEGITIMATE payments that a conversation "
                 "actually caused -- a relative calling to ask for money, a "
                 "friend settling a bill over chat, a shop confirming an order. "
                 "Added after a serving bug exposed the artefact: ambient benign "
                 "conversations were scattered uniformly in time and never "
                 "CAUSED a payment, so a payment made seconds after any call was "
                 "almost certainly a scam. The model learned recency, not "
                 "content: a benign conversation scoring 0.09 that had just "
                 "ended contributed +3.8 log-odds and blocked a genuine family "
                 "transfer in the demo. Only 0.5% of simulated payments followed "
                 "a conversation within 5 minutes, and those were overwhelmingly "
                 "scams. Giving legitimate payments the same timing removes the "
                 "shortcut. This makes the task HARDER and lowers our reported "
                 "numbers; it was fixed because it was wrong, not because it "
                 "helped.",
    },
    "legit_prompt_delay_median_min": {
        "value": 11.0,
        "basis": "GUESSED. Median minutes from a benign prompting conversation "
                 "to the payment it caused. Chosen to OVERLAP the scam families' "
                 "push delays (3-45 min) rather than sit beside them, so that "
                 "recency cannot separate the classes on its own. Tuning this "
                 "away from the scam range would manufacture our own result.",
    },
    "large_legit_to_new_payee_rate": {
        "value": 0.18,
        "basis": "GUESS. Share of a customer's large payments that go to a "
                 "payee never paid before -- rent, fees, hospital, vehicle. "
                 "This is what stops payee-novelty being decisive (C2).",
    },
    "new_device_rate": {"value": 0.05, "basis": "GUESS"},
    "session_seconds_scam_mean": {
        "value": 42.0,
        "basis": "GUESS. A coerced payer hesitates on the confirmation screen. "
                 "Deliberately overlapping with the legitimate mean of 24s: an "
                 "earlier 68s made session time too clean a separator.",
    },
    "amount_edit_scam_lambda": {
        "value": 0.55,
        "basis": "GUESS. Coerced payers retype the amount. Legitimate lambda is "
                 "0.25, so the distributions overlap heavily.",
    },
    "screen_share_benign_rate": {
        "value": 0.012,
        "basis": "GUESS. Legitimate remote support happens; it must overlap with "
                 "the scam signal or screen-share becomes a giveaway.",
    },
    "screen_share_scam_rate_by_family": {
        "value": {"remote_access": 0.55, "fake_bank_officer": 0.12,
                  "digital_arrest": 0.06, "job_task": 0.05,
                  "investment_lure": 0.04, "courier_parcel": 0.02,
                  "utility_disconnect": 0.02, "echallan": 0.02},
        "basis": "GUESS, direction from RBI advisories about AnyDesk/TeamViewer. "
                 "CORRECTED on 2026-12-10: an earlier version applied a single "
                 "0.38 rate to every scam family, which made screen-sharing a "
                 "near-giveaway and tripped the leakage tripwire. Remote access "
                 "is the signature of ONE family, not of scams in general, so "
                 "the rate is now family-conditional. Changed for plausibility, "
                 "before any fusion result was computed.",
    },
    "scam_amount_tail_fraction": {
        "value": 0.45,
        "basis": "GUESS. Share of scam payments that are a large transfer from "
                 "the customer's upper tail. The rest are drawn from the "
                 "customer's ORDINARY amount distribution, because documented "
                 "modus operandi extract in stages -- a small 'verification "
                 "fee' or 'processing charge' first, the large transfer later. "
                 "CORRECTED on 2026-12-10: forcing every scam payment into the "
                 "upper tail gave amount alone a ROC-AUC of 0.85 and tripped "
                 "the tripwire.",
    },
    "recovery_prob_if_held": {
        "value": 0.80,
        "basis": "GUESS. Probability that money is recovered if a payment is held "
                 "during the cooling-off window. Used only by the cost policy, "
                 "never by a model. Swept in the cost sensitivity analysis.",
    },
}


def assumptions_markdown() -> str:
    lines = ["# Simulator assumptions", "",
             "Auto-generated by `aegisx.simulator.assumptions_markdown()`. "
             "Every value the simulator uses that is not fitted to real data "
             "appears here. Lines marked GUESS have no published source and are "
             "the right place to attack this work.", "",
             "| parameter | value | basis |", "|---|---|---|"]
    for k, v in ASSUMPTIONS.items():
        val = json.dumps(v["value"], ensure_ascii=False)
        lines.append(f"| `{k}` | `{val}` | {v['basis']} |")
    return "\n".join(lines) + "\n"


def _a(key: str):
    return ASSUMPTIONS[key]["value"]


# ---------------------------------------------------------------------------
# Scam scripts -- tactic profiles only. The TEXT comes from the real corpus.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScamFamily:
    name: str
    tactics: tuple[str, ...]
    strength: float          # multiplier on compliance; >1 = more persuasive
    push_speed_min: float    # typical minutes from contact to payment
    corpus_hint: tuple[str, ...]  # substrings used to pick matching real texts

SCAM_FAMILIES: tuple[ScamFamily, ...] = (
    ScamFamily("digital_arrest",
               ("authority_impersonation", "threat_of_penalty", "urgency", "secrecy", "payment_redirect"),
               1.45, 55.0, ("cbi", "cyber", "police", "arrest", "digital arrest", "narcotic")),
    ScamFamily("fake_bank_officer",
               ("authority_impersonation", "threat_of_penalty", "urgency", "credential_request", "payment_redirect"),
               1.20, 22.0, ("kyc", "account will be block", "suspend", "yono", "paytm", "bank")),
    ScamFamily("courier_parcel",
               ("authority_impersonation", "threat_of_penalty", "urgency", "payment_redirect"),
               1.05, 35.0, ("courier", "parcel", "customs", "fedex", "shipment")),
    ScamFamily("utility_disconnect",
               ("threat_of_penalty", "urgency", "payment_redirect"),
               0.85, 28.0, ("electricity", "disconnect", "bijli", "meter")),
    ScamFamily("echallan",
               ("authority_impersonation", "threat_of_penalty", "urgency", "payment_redirect"),
               0.80, 30.0, ("challan", "traffic", "rto")),
    ScamFamily("job_task",
               ("reward_lure", "urgency", "payment_redirect"),
               0.95, 90.0, ("job", "task", "telegram", "part time", "work from home")),
    ScamFamily("investment_lure",
               ("reward_lure", "urgency", "secrecy", "payment_redirect"),
               1.10, 240.0, ("invest", "profit", "trading", "return", "lottery", "prize")),
    ScamFamily("remote_access",
               ("authority_impersonation", "remote_access", "credential_request", "urgency"),
               1.30, 18.0, ("anydesk", "teamviewer", "screen", "install", "app")),
)
FAMILY_BY_NAME = {f.name: f for f in SCAM_FAMILIES}


@dataclass
class SimOutput:
    payments: pd.DataFrame
    conversations: pd.DataFrame
    customers: pd.DataFrame
    meta: dict = field(default_factory=dict)


class Simulator:
    def __init__(self, seed: int = 0, overrides: dict | None = None):
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.p = {k: v["value"] for k, v in ASSUMPTIONS.items()}
        if overrides:
            unknown = set(overrides) - set(self.p)
            if unknown:
                raise ValueError(f"unknown assumption override(s): {sorted(unknown)}")
            self.p.update(overrides)

    # -- population ---------------------------------------------------------
    def _customers(self) -> pd.DataFrame:
        n = int(self.p["n_customers"])
        rng = self.rng
        bands = list(self.p["age_bands"])
        probs = np.array([self.p["age_bands"][b] for b in bands], dtype=float)
        probs = probs / probs.sum()
        age_band = rng.choice(bands, size=n, p=probs)

        # Per-customer spending shape. Heavy heterogeneity is what makes a
        # population-level amount threshold useless, which is the point.
        mu = rng.normal(7.4, 0.85, n)          # log-rupees of a typical payment
        sigma = rng.uniform(0.55, 1.35, n)
        txn_rate = np.exp(rng.normal(-1.05, 0.65, n))  # payments/day (~0.35 median)
        income_tier = np.clip((mu - 5.5) / 2.2, 0, 1)

        susc = np.array([self.p["susceptibility_by_age"][b] for b in age_band])
        susc = np.clip(susc * rng.lognormal(0.0, 0.45, n), 0.002, 0.95)

        return pd.DataFrame({
            "customer_id": [f"CUST{i:06d}" for i in range(n)],
            "age_band": age_band,
            "log_amt_mu": mu,
            "log_amt_sigma": sigma,
            "txn_rate_per_day": txn_rate,
            "income_tier": income_tier,
            "account_age_days": rng.integers(45, 5200, n),
            "kyc_tier": rng.choice([1, 2, 3], n, p=[0.15, 0.55, 0.30]),
            "typical_hour": rng.integers(8, 23, n),
            "balance": np.exp(mu + rng.normal(
                float(self.p["balance_log_offset_mu"]), 0.7, n)),
            # INTERNAL ONLY -- never a feature (C6)
            "_susceptibility": susc,
        })

    # -- conversation score source -----------------------------------------
    def _score_pools(self, detector, coercive_texts: Sequence[str],
                     benign_texts: Sequence[str]) -> dict[str, dict]:
        """Score REAL corpus texts with the REAL detector.

        This is what keeps the conversation channel honest: the bank receives
        the output of the actual shipped model on actual corpus text, including
        its misses on coercive text and its false alarms on benign text. We do
        not invent a score distribution.
        """
        pools: dict[str, dict] = {}
        ct = list(coercive_texts)
        bt = list(benign_texts)
        c_scores = detector.predict_proba(ct)[:, 1] if ct else np.array([0.5])
        b_scores = detector.predict_proba(bt)[:, 1] if bt else np.array([0.02])
        pools["coercive"] = {"texts": ct, "scores": c_scores}
        pools["benign"] = {"texts": bt, "scores": b_scores}
        for fam in SCAM_FAMILIES:
            idx = [i for i, t in enumerate(ct)
                   if any(h in t.lower() for h in fam.corpus_hint)]
            if len(idx) < 12:          # fall back to the whole coercive pool
                idx = list(range(len(ct)))
            pools[fam.name] = {
                "texts": [ct[i] for i in idx],
                "scores": c_scores[np.array(idx)],
            }
        return pools

    # -- main ---------------------------------------------------------------
    def run(self, detector, coercive_texts: Sequence[str],
            benign_texts: Sequence[str]) -> SimOutput:
        rng = self.rng
        cust = self._customers()
        days = int(self.p["days"])
        pools = self._score_pools(detector, coercive_texts, benign_texts)

        n = len(cust)
        contacted = rng.random(n) < self.p["scam_contact_rate"]
        fam_names = np.array([f.name for f in SCAM_FAMILIES])
        fam_idx = rng.integers(0, len(SCAM_FAMILIES), n)

        # C3: compliance depends ONLY on the person and the script, never on
        # anything about the payment that the bank will later see.
        strength = np.array([FAMILY_BY_NAME[fam_names[i]].strength for i in fam_idx])
        p_comply = np.clip(cust["_susceptibility"].to_numpy() * strength, 0, 0.98)
        complies = contacted & (rng.random(n) < p_comply)

        conv_rows: list[dict] = []
        pay_rows: list[dict] = []

        # Each customer keeps a payee book so "new payee" is a real fact about
        # their history rather than a label in disguise.
        for i in range(n):
            c = cust.iloc[i]
            cid = c["customer_id"]
            rate = float(c["txn_rate_per_day"])
            n_txn = int(rng.poisson(rate * days))
            n_txn = max(n_txn, 3)

            times = np.sort(rng.uniform(0, days * 24.0, n_txn))
            mu, sg = float(c["log_amt_mu"]), float(c["log_amt_sigma"])
            amounts = np.exp(rng.normal(mu, sg, n_txn))

            payee_book: dict[str, float] = {}
            # a stable set of regulars this customer pays
            n_reg = int(rng.integers(3, 14))
            regulars = [f"P{rng.integers(10**7, 10**8)}" for _ in range(n_reg)]

            # which of this customer's payments are "large" for them
            large_cut = np.exp(mu + 1.3 * sg)

            for k in range(n_txn):
                t_hr = float(times[k])
                amt = float(amounts[k])
                is_large = amt >= large_cut
                # C2: a real share of large legitimate payments go to new payees
                new_payee = bool(is_large and rng.random() < self.p["large_legit_to_new_payee_rate"])
                if new_payee:
                    payee = f"P{rng.integers(10**7, 10**8)}"
                else:
                    payee = regulars[int(rng.integers(0, n_reg))]
                pay_rows.append(self._payment_row(
                    cid, t_hr, amt, payee, payee_book, c, rng,
                    is_scam=0, family="", tactics=(), conv=None))
                payee_book[payee] = t_hr

            # C5: ambient benign conversations, scored by the real detector.
            # Volume matters more than it looks: if benign conversations are
            # rare, "a conversation happened" becomes a proxy for the label and
            # the fusion result is an artefact. See the assumption note on
            # ambient_conversations_per_day.
            amb_rate = float(self.p["ambient_conversations_per_day"]) * float(
                rng.lognormal(0.0, 0.5))
            n_amb = int(rng.poisson(amb_rate * days))
            if n_amb:
                amb_t = rng.uniform(0, days * 24.0, n_amb)
                amb_j = rng.integers(0, len(pools["benign"]["scores"]), n_amb)
                amb_ch = rng.choice(["call", "sms", "chat"], n_amb, p=[0.3, 0.45, 0.25])
                for q in range(n_amb):
                    jj = int(amb_j[q])
                    conv_rows.append({
                        "customer_id": cid, "t_hours": float(amb_t[q]),
                        "channel": str(amb_ch[q]),
                        "score": float(pools["benign"]["scores"][jj]),
                        "text_ref": pools["benign"]["texts"][jj][:180],
                        "true_scam_contact": 0, "family": "", "observed": 1,
                        "tactics": [],
                    })

            # C8: some legitimate payments are CAUSED by a benign conversation.
            #
            # Without this, conversation recency is a free label. Ambient
            # conversations above are scattered uniformly in time, so a payment
            # made minutes after any conversation was essentially always a
            # scam, and the model happily learned "a conversation just ended"
            # instead of "the conversation was coercive". Real life is full of
            # harmless calls that cause an immediate payment.
            #
            # The delay distribution deliberately overlaps the scam families'
            # push delays. See the assumption notes.
            n_prompt = int(rng.binomial(
                n_txn, float(self.p["legit_conversation_prompted_rate"])))
            if n_prompt:
                mine = pay_rows[-n_txn:]
                pick = rng.choice(n_txn, size=n_prompt, replace=False)
                med = float(self.p["legit_prompt_delay_median_min"])
                for q in pick:
                    t_pay = float(mine[int(q)]["t_hours"])
                    delay_min = float(rng.lognormal(np.log(med), 0.9)) + 0.5
                    t_conv = t_pay - delay_min / 60.0
                    if t_conv < 0:
                        continue
                    jj = int(rng.integers(0, len(pools["benign"]["scores"])))
                    conv_rows.append({
                        "customer_id": cid, "t_hours": t_conv,
                        "channel": str(rng.choice(["call", "sms", "chat"],
                                                  p=[0.45, 0.3, 0.25])),
                        "score": float(pools["benign"]["scores"][jj]),
                        "text_ref": pools["benign"]["texts"][jj][:180],
                        "true_scam_contact": 0, "family": "", "observed": 1,
                        "tactics": [],
                    })

            if not contacted[i]:
                continue

            fam = FAMILY_BY_NAME[fam_names[fam_idx[i]]]
            t_contact = float(rng.uniform(0, days * 24.0 - 6))
            pool = pools[fam.name]
            j = int(rng.integers(0, len(pool["scores"])))
            # C4: the handset does not see every contact
            observed = int(rng.random() < self.p["conversation_observed_rate"])
            conv_rows.append({
                "customer_id": cid, "t_hours": t_contact,
                "channel": rng.choice(["call", "sms"], p=[0.7, 0.3]),
                "score": float(pool["scores"][j]),
                "text_ref": pool["texts"][j][:180],
                "true_scam_contact": 1, "family": fam.name,
                "observed": observed, "tactics": list(fam.tactics),
            })

            if not complies[i]:
                continue   # contacted, did not pay -- a negative with evidence

            # C1: the scam amount is drawn from EXACTLY the distribution this
            # customer's own large legitimate payments are drawn from --
            # lognormal(mu, sigma) conditioned on exceeding their own large_cut,
            # by rejection. Not a shifted or widened version of it: the same one.
            # If the two differ at all, amount alone starts to separate the
            # classes and the result is an artefact. Tested in tests/test_simulator.py.
            if rng.random() < self.p["scam_amount_tail_fraction"]:
                amt = None
                for _ in range(200):
                    cand = float(np.exp(rng.normal(mu, sg)))
                    if cand >= large_cut:
                        amt = cand
                        break
                if amt is None:
                    amt = float(large_cut)
            else:
                # staged extraction: an ordinary-looking amount for this customer
                amt = float(np.exp(rng.normal(mu, sg)))
            delay_min = float(abs(rng.normal(fam.push_speed_min, fam.push_speed_min * 0.6))) + 2.0
            t_pay = t_contact + delay_min / 60.0
            mule = f"P{rng.integers(10**7, 10**8)}"
            pay_rows.append(self._payment_row(
                cid, t_pay, amt, mule, payee_book, c, rng,
                is_scam=1, family=fam.name, tactics=fam.tactics,
                conv={"score": conv_rows[-1]["score"], "observed": observed}))

        pay = pd.DataFrame(pay_rows).sort_values("t_hours").reset_index(drop=True)
        conv = pd.DataFrame(conv_rows).sort_values("t_hours").reset_index(drop=True)
        pay["payment_id"] = [f"PAY{i:08d}" for i in range(len(pay))]

        meta = {
            "seed": self.seed,
            "assumptions_used": self.p,
            "n_customers": int(n),
            "n_payments": int(len(pay)),
            "n_scam_payments": int(pay["is_scam"].sum()),
            "scam_payment_rate": round(float(pay["is_scam"].mean()), 6),
            "n_conversations": int(len(conv)),
            "n_true_scam_contacts": int(conv["true_scam_contact"].sum()) if len(conv) else 0,
            "n_contacted_customers": int(contacted.sum()),
            "n_complied": int(complies.sum()),
            "contacted_did_not_pay": int(contacted.sum() - complies.sum()),
            "scam_contacts_unobserved": int(((conv["true_scam_contact"] == 1) & (conv["observed"] == 0)).sum()) if len(conv) else 0,
        }
        return SimOutput(payments=pay, conversations=conv, customers=cust, meta=meta)

    def _payment_row(self, cid, t_hr, amt, payee, payee_book, c, rng,
                     is_scam, family, tactics, conv) -> dict:
        """Build one payment with PRE-AUTHORISATION fields only (C7)."""
        hour = int(t_hr % 24)
        seen = payee in payee_book
        scam = bool(is_scam)
        return {
            "customer_id": cid,
            "t_hours": float(t_hr),
            "hour": hour,
            "amount": float(amt),
            "payee_id": payee,
            "payee_seen_before": int(seen),
            "payee_last_paid_hours_ago": float(t_hr - payee_book[payee]) if seen else np.nan,
            "n_distinct_payees_so_far": int(len(payee_book)),
            "balance_before": float(c["balance"]),
            "account_age_days": int(c["account_age_days"]),
            "kyc_tier": int(c["kyc_tier"]),
            "customer_typical_hour": int(c["typical_hour"]),
            "customer_log_amt_mu": float(c["log_amt_mu"]),
            "customer_log_amt_sigma": float(c["log_amt_sigma"]),
            "is_new_device": int(rng.random() < self.p["new_device_rate"]),
            "screen_share_active": int(rng.random() < (
                self.p["screen_share_scam_rate_by_family"].get(family, 0.03)
                if scam else self.p["screen_share_benign_rate"])),
            # Session behaviour: a coerced payer hesitates and edits. A normal
            # payer on a routine payment does not. Both distributions overlap.
            "session_seconds_on_confirm": float(abs(rng.normal(
                self.p["session_seconds_scam_mean"] if scam else 24.0,
                26 if scam else 16))) + 2,
            "amount_edit_count": int(rng.poisson(
                self.p["amount_edit_scam_lambda"] if scam else 0.25)),
            # labels / internals -- stripped before modelling
            "is_scam": int(is_scam),
            "_family": family,
            "_tactics": list(tactics),
        }
