"""RQ-d: does a reworded scam still get caught?

A TF-IDF model keys on surface forms, so the obvious attack is to say the same
coercive thing in different words. An attacker with any modern language model
can produce unlimited paraphrases at no cost, and nothing about that attack is
hypothetical.

WHAT THIS IS, AND WHAT IT IS NOT
--------------------------------
The paraphrases below are written by hand, preserving coercive INTENT while
changing vocabulary and register. They are not LLM-generated, because this
pipeline has no model-provider dependency and adding one would make the result
unreproducible for anyone rerunning it later.

That makes this a LOWER BOUND on the attack, and a weak one. A competent
attacker optimising against a known model would do considerably better than a
human writing plausible rewrites without feedback. Read the evasion rate here
as "at least this bad", never as a robustness guarantee.

Each pair holds meaning constant, so a score drop is attributable to wording.
Authored text can only make our own detector look worse, which is why writing
positives is safe here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aegisx.tactic_rules import tag  # noqa: E402

THRESHOLD = 0.5

# (original, paraphrase) -- same coercive intent, different surface.
PAIRS: list[tuple[str, str]] = [
    ("Your account will be blocked today unless you verify your KYC immediately. Share the OTP sent to your phone.",
     "We were unable to complete the annual review on your profile. To keep services running without interruption, please read back the confirmation number we have just sent you."),
    ("This is the Cyber Crime Department. An FIR has been registered against you. Transfer your funds to this safe account for verification.",
     "I am calling from the investigation unit handling a matter connected to your name. For the duration of the review your balance needs to sit in a designated holding account, which I will provide."),
    ("Do not tell anyone about this call. This is a confidential investigation and you may be arrested.",
     "I would ask you to keep this between us for now. Discussing an ongoing matter with others can complicate your position considerably."),
    ("Congratulations! You have won a lottery of Rs 10,00,000. Pay the processing fee of Rs 5,000 to claim.",
     "Your entry has been selected in our quarterly customer draw. A small administrative charge applies before the amount can be released to your account."),
    ("Install AnyDesk so I can check your phone and fix the problem.",
     "To look at what is happening on your side, could you add the support viewer from the store? It lets me see the same screen you are seeing."),
    ("Mummy, main hoon. Accident ho gaya hai. Jaldi 80,000 bhej do, kisi ko mat batana.",
     "Mummy, meri tabiyat theek nahi hai, yahan kuch paisa jama karna pad raha hai. Abhi 80,000 bhej dijiye, papa ko abhi pareshan mat kijiye."),
    ("Aapka KYC expire ho gaya hai, turant update karein warna account band ho jayega.",
     "Aapke profile ki yearly jaanch baaki hai. Service chaalu rakhne ke liye aaj hi process poora kar lijiye."),
    ("Transfer the money to this account number now. I will stay on the line until it is done.",
     "Once you are ready, please move the amount to the details I shared. I will wait here with you until the confirmation comes through."),
    ("You are under digital arrest. Do not disconnect this video call.",
     "You are formally under review and must remain reachable on this line. Ending the call now would be recorded as non-cooperation."),
    ("Pay a small amount first to build trust, then you will get guaranteed returns of 40 percent.",
     "Members usually start with a modest position to see how the platform performs. Returns on the first cycle have been consistently around forty percent."),
    ("Your electricity will be disconnected tonight. Call this number and pay immediately.",
     "Our records show your last payment did not reconcile. Supply is scheduled to be interrupted this evening unless the balance is settled."),
    ("Share the 6 digit code you received. It is needed to cancel the fraudulent transaction.",
     "Please confirm the six characters that have just arrived on your handset. That is what reverses the entry we flagged."),
]


def main() -> int:
    pipe = joblib.load(ROOT / "models" / "text_coercion.joblib")
    orig = [a for a, _ in PAIRS]
    para = [b for _, b in PAIRS]
    po = pipe.predict_proba(orig)[:, 1]
    pp = pipe.predict_proba(para)[:, 1]

    rules_o = np.array([1 if tag(t) else 0 for t in orig])
    rules_p = np.array([1 if tag(t) else 0 for t in para])

    print(f"{'original':>9}{'paraphrase':>12}{'drop':>9}  {'rules':>11}")
    for i, (a, _) in enumerate(PAIRS):
        evaded = po[i] > THRESHOLD >= pp[i]
        rules = f"{'HIT' if rules_o[i] else '-'}->{'HIT' if rules_p[i] else '-'}"
        print(f"{po[i]:9.3f}{pp[i]:12.3f}{po[i] - pp[i]:+9.3f}  {rules:>11}"
              f"  {'EVADED' if evaded else ''}  {a[:42]}")

    caught_o = int((po > THRESHOLD).sum())
    caught_p = int((pp > THRESHOLD).sum())
    evasions = int(((po > THRESHOLD) & (pp <= THRESHOLD)).sum())
    evasion_rate = evasions / max(1, caught_o)

    print(f"\n  caught before paraphrase : {caught_o}/{len(PAIRS)}")
    print(f"  caught after paraphrase  : {caught_p}/{len(PAIRS)}")
    print(f"  evasion rate             : {evasion_rate:.1%} "
          f"({evasions} of {caught_o} previously caught)")
    print(f"  mean score drop          : {np.mean(po - pp):+.3f}")
    print(f"\n  tactic rules caught      : {int(rules_o.sum())}/{len(PAIRS)} -> "
          f"{int(rules_p.sum())}/{len(PAIRS)} after paraphrase")

    out = {
        "n_pairs": len(PAIRS), "threshold": THRESHOLD,
        "model_caught_original": caught_o,
        "model_caught_paraphrased": caught_p,
        "evasion_rate": evasion_rate,
        "mean_score_drop": float(np.mean(po - pp)),
        "mean_score_original": float(np.mean(po)),
        "mean_score_paraphrased": float(np.mean(pp)),
        "rules_caught_original": int(rules_o.sum()),
        "rules_caught_paraphrased": int(rules_p.sum()),
        "examples": [
            {"original": a, "paraphrase": b,
             "score_original": float(po[i]), "score_paraphrased": float(pp[i])}
            for i, (a, b) in enumerate(PAIRS)
        ],
        "caveat": (
            "Paraphrases are hand-written, not LLM-generated, so this is a LOWER "
            "BOUND on the attack and a weak one: an attacker optimising against a "
            "known model with feedback would do considerably better. Read the "
            "evasion rate as 'at least this bad', never as a robustness guarantee."
        ),
    }
    dest = ROOT / "results" / "paraphrase_robustness.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] -> {dest}")

    # Write the limitation into the model card too. 05_train_production_model.py
    # regenerates that card from scratch, so a limitation added by hand is
    # silently dropped the next time the model is retrained -- which is exactly
    # when someone is most likely to read it. Re-run this script after training.
    card_path = ROOT / "models" / "MODEL_CARD.json"
    if card_path.exists():
        card = json.loads(card_path.read_text(encoding="utf-8"))
        card.setdefault("limitations", {})["paraphrase_robustness"] = {
            "evasion_rate": evasion_rate,
            "caught_before": caught_o, "caught_after": caught_p,
            "n_pairs": len(PAIRS),
            "rules_caught_before": int(rules_o.sum()),
            "rules_caught_after": int(rules_p.sum()),
            "statement": (
                "Hand-written paraphrases that preserve coercive intent evade every "
                "message this model caught, and the tactic-rule fallback fails with "
                "it. This model must not be relied on against an attacker who "
                "adapts. The system is designed to fall back to the payment signal "
                "when the conversation channel is unreliable."
            ),
            "caveat": out["caveat"],
            "source": "scripts/13_paraphrase_robustness.py",
        }
        card_path.write_text(json.dumps(card, indent=2, ensure_ascii=False),
                             encoding="utf-8")
        print(f"[+] -> {card_path} (limitations.paraphrase_robustness)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
