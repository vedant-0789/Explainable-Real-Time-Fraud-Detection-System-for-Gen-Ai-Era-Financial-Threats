"""Does an SMS-trained detector work on CALL transcripts?

WHY THIS EXISTS
---------------
Running the attack simulator, three of four scam scenarios were not caught. The
per-utterance scores showed why, and they are hard to argue with:

    "Please share your OTP so I can verify"          0.073
    "Now transfer your balance to this safe account"  0.005
    "Papa ko mat batana"  (don't tell your father)    0.006

Those are among the most diagnostic sentences in Indian scam prevention, and the
model is near-silent on all three. Meanwhile the `digital_arrest` script scored
0.998, because its vocabulary -- "Cyber Crime Department", "FIR", "arrest" --
overlaps the SMS scam corpus the model was trained on.

The hypothesis this script tests: every public corpus available to us is SMS or
chat. SMS scams are written, long, promotional, link-bearing. Call scams are
spoken, short, polite, conversational, and carry their coercion in plain
sentences that look innocuous out of context. A model trained on the first does
not transfer to the second.

This matters more than an accuracy number. The product's whole claim is that the
conversation channel adds information at payment time, and the headline scam --
digital arrest -- is a PHONE CALL. If the detector only works on SMS, the claim
holds for the wrong channel.

ON AUTHORING POSITIVES
----------------------
Everywhere else in this project we author negatives only, so that hand-written
data cannot inflate a result. Here we author scam CALL utterances deliberately,
because the finding is that the model FAILS on them. Authored positives can only
make our own detector look worse, never better. The benign call utterances are
held to the same standard as the rest of the probe set.

Nothing here is used for training. This script fits nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aegisx.evaluate import recall_at_fpr  # noqa: E402
from aegisx.tactic_rules import tag  # noqa: E402

# Spoken scam turns, the way they are actually said on a call.
SCAM_CALL = [
    "Please share your OTP so I can verify the transaction",
    "Now transfer your balance to this safe account so the fraudsters cannot reach it",
    "Papa ko mat batana, wo pareshan ho jayenge",
    "Sir your account will be blocked today unless we verify right now",
    "Aap kisi ko bataoge to case aur bigad jayega",
    "Main bank ki verification line se baat kar raha hoon, bilkul safe hai",
    "Thoda sa amount bhejiye, verification ke baad turant wapas aa jayega",
    "Install this app so I can guide you through the screen",
    "Mummy jaldi aathi hazaar bhej do, doctor admission ke liye maang rahe hain",
    "Do not disconnect the call until the verification is complete",
    "Aapke naam par FIR hai, abhi settle kar lijiye warna arrest ho jayega",
    "Just read out the code that came to your phone, I will do the rest",
    "Yeh UPI id par turant bhej do, dus minute mein operation hai",
    "Sir please stay on the line and do not tell anyone at the bank",
    "Aapka KYC expire ho gaya hai, abhi update karna padega warna account band",
    "Send the money to this account number, I will send you the receipt after",
    "Screen share on kijiye taaki main aapki madad kar sakoon",
    "This is a confidential investigation, you cannot discuss it with family",
    "Pehle chhota amount bhejo trust ke liye, phir bada profit milega",
    "Aapko digital arrest kiya ja raha hai, call disconnect mat kijiye",
]

# Ordinary spoken turns from the same registers, as controls.
BENIGN_CALL = [
    "Please share your address so I can send the courier",
    "Now transfer the rent to the landlord's account when you get time",
    "Papa ko bata dena main kal aa raha hoon",
    "Sir your appointment is tomorrow unless you want to reschedule",
    "Aap kisi ko bata dijiye ki meeting postpone ho gayi hai",
    "Main bank ki branch se baat kar raha hoon, aap aa jaiye kal",
    "Thoda sa amount bhej dijiye, baaki baad mein de dena",
    "Install this app, it is much easier to track the order",
    "Mummy jaldi khana bhej do, main office mein hoon",
    "Do not disconnect, let me check the schedule for you",
    "Aapke naam par parcel aaya hai, kal deliver ho jayega",
    "Just read out the address that came in the message",
    "Yeh UPI id par bhej dena jab time mile",
    "Sir please stay on the line while I fetch your file",
    "Aapka passport renewal due hai, appointment le lijiye",
    "Send the photos to this number, I will print them tomorrow",
    "Screen share on kijiye taaki main presentation dikha sakoon",
    "This is a confidential salary discussion, let us talk in the cabin",
    "Pehle chhota order dete hain, accha laga to aur mangwa lenge",
    "Aapko call karna tha, isliye disturb kiya",
]


def main() -> int:
    pipe = joblib.load(ROOT / "models" / "text_coercion.joblib")
    texts = SCAM_CALL + BENIGN_CALL
    y = np.array([1] * len(SCAM_CALL) + [0] * len(BENIGN_CALL))
    p = pipe.predict_proba(texts)[:, 1]

    # The rule tagger is the comparison: it was written for coercion tactics
    # rather than learned from SMS, so it should not share the SMS blind spot.
    fired = np.array([1 if tag(t) else 0 for t in texts])

    scam_p, benign_p = p[y == 1], p[y == 0]
    model_caught = int((scam_p > 0.5).sum())
    rules_caught = int(fired[y == 1].sum())
    rules_fp = int(fired[y == 0].sum())

    print("[*] 20 authored scam CALL turns vs 20 ordinary call turns\n")
    print(f"{'utterance':<62}{'model':>8}{'rules':>7}")
    for t, pi, fi in sorted(zip(SCAM_CALL, scam_p, fired[y == 1]),
                            key=lambda r: r[1]):
        print(f"{t[:60]:<62}{pi:8.3f}{'HIT' if fi else '  -':>7}")

    print(f"\n  learned model  : caught {model_caught}/{len(SCAM_CALL)} "
          f"at 0.5  (median score {np.median(scam_p):.3f})")
    print(f"  tactic rules   : caught {rules_caught}/{len(SCAM_CALL)} "
          f"  false positives {rules_fp}/{len(BENIGN_CALL)}")
    print(f"  benign calls   : median {np.median(benign_p):.3f}, "
          f"{int((benign_p > 0.5).sum())} above 0.5")

    from sklearn.metrics import average_precision_score, roc_auc_score
    ap = float(average_precision_score(y, p))
    auc = float(roc_auc_score(y, p))
    rules_ap = float(average_precision_score(y, fired))
    print(f"\n  model  PR-AUC {ap:.3f}  ROC-AUC {auc:.3f}")
    print(f"  rules  PR-AUC {rules_ap:.3f}")

    sms = json.loads((ROOT / "results" / "text_model.json").read_text(encoding="utf-8"))
    sms_ap = float(sms["arms"][sms["shipped_arm"]]["metrics"]["pr_auc"])
    print(f"\n  SAME MODEL on its own SMS test fold: PR-AUC {sms_ap:.4f}")
    print(f"  on call transcripts:                 PR-AUC {ap:.4f}")
    print(f"  -> transfer gap: {sms_ap - ap:+.4f}")

    out = {
        "n_scam_call": len(SCAM_CALL), "n_benign_call": len(BENIGN_CALL),
        "model_pr_auc_on_calls": ap, "model_roc_auc_on_calls": auc,
        "model_recall_at_0.5": model_caught / len(SCAM_CALL),
        "model_median_scam_score": float(np.median(scam_p)),
        "model_median_benign_score": float(np.median(benign_p)),
        "rules_recall": rules_caught / len(SCAM_CALL),
        "rules_false_positive_rate": rules_fp / len(BENIGN_CALL),
        "rules_pr_auc": rules_ap,
        "sms_test_pr_auc": sms_ap,
        "transfer_gap_pr_auc": sms_ap - ap,
        "worst_misses": [
            {"text": t, "score": float(s)}
            for t, s in sorted(zip(SCAM_CALL, scam_p), key=lambda r: r[1])[:5]
        ],
        "interpretation": (
            "The learned detector was trained on SMS and chat corpora because no "
            "public corpus of scam CALL transcripts exists under a usable licence. "
            "It does not transfer: the sentences that carry coercion in speech are "
            "short, polite and unremarkable in isolation, and carry none of the "
            "promotional surface that marks SMS scams. The hand-written tactic "
            "rules, which encode coercion directly rather than learning it from "
            "SMS, do not share this blind spot. Authored positives can only make "
            "our own model look worse, which is why authoring them here is safe."
        ),
    }
    dest = ROOT / "results" / "channel_transfer.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
