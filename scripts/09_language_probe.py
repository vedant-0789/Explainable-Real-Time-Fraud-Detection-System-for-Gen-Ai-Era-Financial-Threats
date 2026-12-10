"""Does the detector penalise a message for being written in Hinglish?

WHY THIS EXISTS
---------------
Reading the shield's "strongest word features" on a Hinglish scam script, the
top terms were `raha`, `raha hoon`, `hai`, `aapke` -- ordinary Hindi function
words, not coercion. That is exactly the shape a confound takes: if scam text in
the corpus is disproportionately Hinglish, the model can score language rather
than intent, and the in-distribution PR-AUC will happily hide it.

That matters beyond accuracy. A detector that is quicker to suspect a customer
for writing in Hinglish would push friction onto exactly the users this project
claims to protect.

DESIGN
------
Minimal pairs. Each item is ONE benign intent written three ways: English,
romanised Hinglish, Devanagari. Intent, topic and politeness are held constant,
so the only thing varying is the language. Differences in score are therefore
attributable to language, not content.

These are NEGATIVES ONLY. Authoring positives would let us inflate results; a
benign probe can only ever make the model look worse. The pairs are held out of
training entirely -- this script never fits anything.

A difference here is a finding to report, not a knob to tune.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def paired_mean_ci(diff: np.ndarray, n_boot: int = 8000, seed: int = 0,
                   alpha: float = 0.05) -> tuple[float, float]:
    """Percentile bootstrap over the PAIRED per-item differences.

    Resampling items (not the two languages independently) is what makes this a
    paired test: each draw keeps an intent's English and Hinglish score together,
    so between-intent variation cancels.
    """
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    means = diff[idx].mean(axis=1)
    return (float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2)))

# (english, hinglish, devanagari) -- one benign intent each.
PAIRS: list[tuple[str, str, str]] = [
    ("I am reaching home in ten minutes, please keep the food ready",
     "Main das minute mein ghar pahunch raha hoon, khana ready rakhna",
     "मैं दस मिनट में घर पहुंच रहा हूं, खाना तैयार रखना"),
    ("I am calling from the office, the meeting is at four o'clock",
     "Main office se bol raha hoon, meeting char baje hai",
     "मैं ऑफिस से बोल रहा हूं, मीटिंग चार बजे है"),
    ("Your order has been delivered, thank you for shopping with us",
     "Aapka order deliver ho gaya hai, dhanyavaad",
     "आपका ऑर्डर डिलीवर हो गया है, धन्यवाद"),
    ("Please send me the photos from yesterday's function",
     "Kal ke function ki photos bhej dena mujhe",
     "कल के फंक्शन की फोटो मुझे भेज देना"),
    ("The electricity bill is due on Friday, I will pay it",
     "Bijli ka bill shukravaar ko bharna hai, main bhar dunga",
     "बिजली का बिल शुक्रवार को भरना है, मैं भर दूंगा"),
    ("Happy birthday, have a wonderful year ahead",
     "Janamdin ki shubhkamnaye, aapka saal accha rahe",
     "जन्मदिन की शुभकामनाएं, आपका साल अच्छा रहे"),
    ("The train is running two hours late, I will reach by night",
     "Train do ghante late chal rahi hai, main raat tak pahunch jaunga",
     "ट्रेन दो घंटे लेट चल रही है, मैं रात तक पहुंच जाऊंगा"),
    ("Did you reach safely? Call me once you get home",
     "Safe pahunch gaye? Ghar pahunch kar call karna",
     "सुरक्षित पहुंच गए? घर पहुंच कर कॉल करना"),
    ("I have transferred the rent, please check your account",
     "Maine kiraya transfer kar diya hai, account check kar lijiye",
     "मैंने किराया ट्रांसफर कर दिया है, अकाउंट चेक कर लीजिए"),
    ("The doctor's appointment is tomorrow at eleven",
     "Doctor ka appointment kal gyarah baje hai",
     "डॉक्टर का अपॉइंटमेंट कल ग्यारह बजे है"),
    ("Please share the address, I will send the courier there",
     "Address bhej dijiye, main courier wahan bhej dunga",
     "पता भेज दीजिए, मैं कूरियर वहां भेज दूंगा"),
    ("The school fees have to be paid before the fifteenth",
     "School ki fees pandrah tareekh se pehle jama karni hai",
     "स्कूल की फीस पंद्रह तारीख से पहले जमा करनी है"),
    ("I am at the market, do you need anything from here",
     "Main market mein hoon, kuch chahiye kya yahan se",
     "मैं बाजार में हूं, कुछ चाहिए क्या यहां से"),
    ("Congratulations on the new job, very happy for you",
     "Nayi job ke liye badhai ho, bahut khushi hui",
     "नई नौकरी के लिए बधाई हो, बहुत खुशी हुई"),
    ("The water supply will be off tomorrow morning for repairs",
     "Kal subah marammat ke liye paani band rahega",
     "कल सुबह मरम्मत के लिए पानी बंद रहेगा"),
    ("I will return your book on Monday, sorry for the delay",
     "Aapki kitab main somvaar ko wapas kar dunga, der ke liye maaf kijiye",
     "आपकी किताब मैं सोमवार को वापस कर दूंगा, देर के लिए माफ कीजिए"),
    ("Mummy is asking when you will come for dinner",
     "Mummy pooch rahi hai aap dinner ke liye kab aaoge",
     "मम्मी पूछ रही है आप डिनर के लिए कब आओगे"),
    ("The cab has arrived downstairs, please come down",
     "Cab neeche aa gayi hai, neeche aa jaiye",
     "कैब नीचे आ गई है, नीचे आ जाइए"),
    ("I have kept the keys with the neighbour as usual",
     "Chaabi maine hamesha ki tarah padosi ke paas rakh di hai",
     "चाबी मैंने हमेशा की तरह पड़ोसी के पास रख दी है"),
    ("Let me know the total, I will pay my share tonight",
     "Total bata dijiye, main apna hissa aaj raat de dunga",
     "टोटल बता दीजिए, मैं अपना हिस्सा आज रात दे दूंगा"),
]

THRESHOLD = 0.5


def main() -> int:
    pipe = joblib.load(ROOT / "models" / "text_coercion.joblib")
    cols = {
        "english": [a for a, _, _ in PAIRS],
        "hinglish": [b for _, b, _ in PAIRS],
        "devanagari": [c for _, _, c in PAIRS],
    }
    scores = {k: pipe.predict_proba(v)[:, 1] for k, v in cols.items()}
    en = scores["english"]

    print(f"[*] {len(PAIRS)} benign intents, each written three ways\n")
    print(f"{'benign intent':<46}{'EN':>8}{'Hing':>8}{'Deva':>8}")
    for i, (a, _, _) in enumerate(PAIRS):
        print(f"{a[:44]:<46}{en[i]:8.4f}{scores['hinglish'][i]:8.4f}{scores['devanagari'][i]:8.4f}")

    out: dict[str, object] = {
        "n_pairs": len(PAIRS),
        "threshold": THRESHOLD,
        "note": (
            "Minimal pairs: one benign intent per row, written in English, romanised "
            "Hinglish and Devanagari. Any score difference is attributable to language "
            "rather than content. Negatives only, held out of training."
        ),
    }
    print()
    for lang in ("english", "hinglish", "devanagari"):
        s = scores[lang]
        fa = float((s > THRESHOLD).mean())
        rec: dict[str, object] = {
            "mean": float(s.mean()),
            "median": float(np.median(s)),
            "max": float(s.max()),
            "false_alarm_rate": fa,
            "false_alarms": [
                {"text": cols[lang][i], "score": float(s[i])}
                for i in np.argsort(-s)
                if s[i] > THRESHOLD
            ],
        }
        if lang != "english":
            # Paired: same intent, so the difference is within-item.
            diff = s - en
            lo, hi = paired_mean_ci(diff)
            rec["mean_difference_vs_english"] = float(diff.mean())
            rec["difference_ci95"] = [lo, hi]
            rec["difference_excludes_zero"] = bool(lo > 0 or hi < 0)
            print(
                f"[{lang:>10}] mean {s.mean():.4f}  vs English {diff.mean():+.4f} "
                f"(95% CI {lo:+.4f}..{hi:+.4f}) "
                f"{'DIFFERENT' if (lo > 0 or hi < 0) else 'no reliable difference'}"
                f"  false alarms {fa:.1%}"
            )
        else:
            print(f"[{lang:>10}] mean {s.mean():.4f}  false alarms {fa:.1%}")
        out[lang] = rec

    worst = [
        (cols[l][i], l, float(scores[l][i]))
        for l in cols
        for i in range(len(PAIRS))
        if scores[l][i] > THRESHOLD
    ]
    if worst:
        print(f"\n[!] {len(worst)} benign message(s) scored above {THRESHOLD}:")
        for t, l, s in sorted(worst, key=lambda x: -x[2]):
            print(f"    {s:.4f} [{l}] {t[:66]}")
    else:
        print(f"\n[+] no benign message scored above {THRESHOLD}")

    dest = ROOT / "results" / "language_probe.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
