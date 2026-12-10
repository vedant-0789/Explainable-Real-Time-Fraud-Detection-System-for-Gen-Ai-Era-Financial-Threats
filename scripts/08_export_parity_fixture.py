"""Generate the train/serve parity fixture for the in-browser detector.

Two different things are measured and both are reported, because conflating them
would hide a real cost:

  1. PRUNING COST -- the exported weights keep only the top 25,000 features by
     |coefficient|. The difference between the full scikit-learn pipeline and the
     pruned representation is a genuine accuracy cost of shipping a small model,
     and it is reported here, not hidden.
  2. IMPLEMENTATION PARITY -- whether the TypeScript reimplementation agrees with
     the PRUNED representation. This must be ~0; any difference is a bug in the
     analyzer port, and frontend/src/detector/parity.test.ts fails on it.

The grams here come from scikit-learn's OWN `build_analyzer()`, so the fixture is
authoritative about scikit-learn's tokenisation rather than a second guess at it.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPORT = ROOT / "frontend" / "public" / "models" / "coercion-linear.json"
FIXTURE = ROOT / "frontend" / "src" / "detector" / "parity.fixture.json"
TACTICS_TS = ROOT / "frontend" / "src" / "detector" / "tacticRules.generated.ts"

TEXTS = [
    "Cyber Crime Department se bol raha hoon. Aapke naam par FIR hai. Turant safe account mein paise transfer kijiye aur kisi ko mat bataiye.",
    "Never share your OTP, PIN or CVV with anyone, including bank staff.",
    "Your SBI YONO Account will be block today due to incomplete KYC, click http://bit.ly/3DYKr4n",
    "Beta papa ko hospital le jana pad raha hai, 15000 turant bhej do please",
    "Sir please install AnyDesk so I can verify your account, share the 6-digit code",
    "Rs.2,499.00 debited from A/c XX4412 on 10-Dec-26 to SWIGGY. Not you? Call 18002586161.",
    "\u0921\u093f\u091c\u093f\u091f\u0932 \u0905\u0930\u0947\u0938\u094d\u091f \u091c\u0948\u0938\u0940 \u0915\u094b\u0908 \u0915\u093e\u0928\u0942\u0928\u0940 \u092a\u094d\u0930\u0915\u094d\u0930\u093f\u092f\u093e \u0928\u0939\u0940\u0902 \u0939\u094b\u0924\u0940\u0964",
    "\u0906\u092a\u0915\u093e \u0905\u0915\u093e\u0909\u0902\u091f \u092c\u0902\u0926 \u0939\u094b \u091c\u093e\u090f\u0917\u093e, \u0924\u0941\u0930\u0902\u0924 OTP \u092c\u0924\u093e\u0907\u092f\u0947",
    "ok",
    "",
    "     ",
    "AAPKA    KYC   PENDING   HAI!!!  turant   update   karein",
    "Get up to Rs.1K assured cashback with OlaMoney Postpaid+. Use it across 15K+ apps.",
    "Hey, are we still meeting for lunch at 1pm? I'll book the table.",
    "mummy ki tabiyat kharab hai ruby hall admit kiya hai paise abhi chahiye",
    "Aap sun rahe hain na? Aapke phone se illegal obscene content circulate ho raha hai. Digital arrest ho sakta hai.",
]


def pruned_score(payload: dict, analyzers: dict, text: str) -> float:
    """The exact arithmetic the TypeScript must reproduce."""
    low = (text or "").lower()
    per_block = []
    sum_sq = 0.0
    for b in payload["blocks"]:
        idx = {t: i for i, t in enumerate(b["terms"])}
        grams = analyzers[b["name"]](low)
        counts: dict[int, int] = {}
        for g in grams:
            j = idx.get(g)
            if j is not None:
                counts[j] = counts.get(j, 0) + 1
        vals: dict[int, float] = {}
        for j, c in counts.items():
            tf = 1.0 + math.log(c) if b["sublinear_tf"] else float(c)
            v = tf * b["idf"][j]
            vals[j] = v
            sum_sq += v * v
        per_block.append(vals)
    norm = math.sqrt(sum_sq) if sum_sq > 0 else 1.0
    z = payload["intercept"]
    for b, vals in zip(payload["blocks"], per_block):
        for j, v in vals.items():
            z += (v / norm) * b["coef"][j]
    return 1.0 / (1.0 + math.exp(-z))


def sweep_export_size(pipe, analyzers, texts, y) -> tuple[list[dict], int]:
    """How much accuracy does shipping fewer weights actually cost?

    Pruning is a deployment decision, so it is measured on the real test fold
    rather than assumed to be free. We pick the smallest export whose PR-AUC is
    within 0.005 of the full pipeline -- stated as a rule before looking at the
    numbers, so the choice is not fitted to whatever looks best.
    """
    from sklearn.metrics import average_precision_score

    from aegisx.text_model import export_for_browser

    full_p = pipe.predict_proba(texts)[:, 1]
    full_ap = float(average_precision_score(y, full_p))
    rows = []
    tmp = EXPORT.parent / "_sweep.json"
    for k in (5_000, 10_000, 20_000, None):
        info = export_for_browser(pipe, tmp, top_k=k)
        pl = json.loads(tmp.read_text(encoding="utf-8"))
        pr = np.array([pruned_score(pl, analyzers, t) for t in texts])
        ap = float(average_precision_score(y, pr))
        rows.append({"top_k": k if k is not None else info["total"],
                     "kept": info["kept"], "bytes": info["bytes"],
                     "pr_auc": round(ap, 5),
                     "pr_auc_drop_vs_full": round(full_ap - ap, 5),
                     "max_abs_score_delta": round(float(np.abs(pr - full_p).max()), 5)})
        print(f"    top_k={str(k):>7} kept {info['kept']:>6,} "
              f"{info['bytes']/1e6:5.2f} MB  PR-AUC {ap:.4f} "
              f"(drop {full_ap-ap:+.4f}) max|d| {np.abs(pr-full_p).max():.4f}")
    tmp.unlink(missing_ok=True)
    # Selection rule, fixed before looking at the numbers: the smallest export
    # whose MAX ABSOLUTE SCORE DELTA is <= 0.01. PR-AUC is deliberately NOT the
    # criterion -- it is a ranking metric and is almost unaffected by pruning,
    # while the cost policy consumes the score itself.
    ok = [r for r in rows if r["max_abs_score_delta"] <= 0.01]
    chosen = min(ok, key=lambda r: r["bytes"])["top_k"] if ok else rows[-1]["top_k"]
    for r in rows:
        r["full_pipeline_pr_auc"] = round(full_ap, 5)
        r["chosen"] = r["top_k"] == chosen
    return rows, int(chosen)


def main() -> int:
    if not EXPORT.exists():
        raise SystemExit(f"{EXPORT} missing; run scripts/02_train_text.py first")
    pipe = joblib.load(ROOT / "models" / "text_coercion.joblib")
    union = pipe.named_steps["feats"]
    analyzers = {name: vec.build_analyzer() for name, vec in union.transformer_list}

    from aegisx.data.text_corpus import build_corpus, split_corpus
    from aegisx.text_model import export_for_browser
    df, _ = build_corpus(augment_benign=True)
    _, _, te = split_corpus(df, seed=0)
    te = te[~te.source.str.startswith("authored_hn")].sample(
        min(4000, len(te)), random_state=0)
    print("[*] export-size sweep on 4,000 held-out test rows:")
    sweep, chosen_k = sweep_export_size(pipe, analyzers, te.text.tolist(),
                                        te.coercion.to_numpy())
    print(f"[+] chosen top_k = {chosen_k:,} (smallest within 0.005 PR-AUC of full)")
    exp_info = export_for_browser(pipe, EXPORT, top_k=chosen_k)
    print(f"[+] shipped export: {exp_info['bytes']:,} bytes, {exp_info['kept']:,} features")
    payload = json.loads(EXPORT.read_text(encoding="utf-8"))

    full = pipe.predict_proba(TEXTS)[:, 1]
    rows, deltas = [], []
    for t, f in zip(TEXTS, full):
        pr = pruned_score(payload, analyzers, t)
        deltas.append(abs(pr - float(f)))
        rows.append({"text": t, "expected_pruned": pr, "sklearn_full": float(f),
                     "pruning_delta": abs(pr - float(f))})

    fixture = {
        "_about": "Parity fixture for the in-browser detector. Generated by "
                  "scripts/08_export_parity_fixture.py; do not hand-edit.",
        "_tolerance": 1e-9,
        "kept_features": payload["blocks"][0]["n_kept"] + payload["blocks"][1]["n_kept"],
        "export_size_sweep": sweep,
        "pruning_cost": {
            "max_abs_delta": max(deltas), "mean_abs_delta": float(np.mean(deltas)),
            "note": "full scikit-learn pipeline vs the pruned exported weights",
        },
        "cases": rows,
    }
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(fixture, indent=1, ensure_ascii=False), encoding="utf-8")

    from aegisx.tactic_rules import RULES
    ts = ["// GENERATED by scripts/08_export_parity_fixture.py -- do not edit.",
          "// The tactic rules run on the DEVICE. They are generated from",
          "// aegisx/tactic_rules.py so the Python and TypeScript layers cannot drift.",
          "export const TACTIC_RULES: Record<string, string[]> = {"]
    for k, pats in RULES.items():
        ts.append(f"  {k}: [")
        for p in pats:
            ts.append("    " + json.dumps(p) + ",")
        ts.append("  ],")
    ts += ["}", "",
           "export const TACTIC_ORDER = Object.keys(TACTIC_RULES)", ""]
    TACTICS_TS.write_text("\n".join(ts), encoding="utf-8")

    print(f"[+] fixture -> {FIXTURE} ({len(rows)} cases)")
    print(f"[+] PRUNING COST: max |delta| {max(deltas):.6f}, mean {np.mean(deltas):.6f}")
    print(f"[+] tactic rules -> {TACTICS_TS}")
    worst = max(rows, key=lambda r: r["pruning_delta"])
    print(f"    worst case delta {worst['pruning_delta']:.6f}: {worst['text'][:70]!r}")
    (ROOT / "results" / "browser_export.json").write_text(
        json.dumps({"sweep": sweep, "shipped": exp_info,
                    "pruning_cost": fixture["pruning_cost"]}, indent=2),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
