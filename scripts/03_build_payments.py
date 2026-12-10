"""Run the simulator, build features, and report whether the problem is HARD.

The tripwire: if payment-only features already separate scams nearly perfectly,
the generator is broken, not the model. We check it here and fail loudly.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aegisx.data.text_corpus import build_corpus, split_corpus  # noqa: E402
from aegisx.features import (  # noqa: E402
    PAYMENT_FEATURES, assert_no_leakage, build_conversation_features,
    build_payment_features, temporal_split,
)
from aegisx.simulator import Simulator, assumptions_markdown  # noqa: E402

RESULTS = ROOT / "results"
PROC = ROOT / "data" / "processed"
TRIPWIRE_PR_AUC = 0.75


def text_pools(seed: int = 0) -> tuple[list[str], list[str]]:
    """Conversation text comes from the corpus TEST side, so the detector has
    not memorised it. Scoring training text would make the conversation channel
    look better than it is."""
    df, _ = build_corpus(augment_benign=True)
    _, _, te = split_corpus(df, seed=seed)
    coercive = te.loc[te["coercion"] == 1, "text"].astype(str).tolist()
    benign = te.loc[te["coercion"] == 0, "text"].astype(str).tolist()
    return coercive, benign


def main(seed: int = 0) -> int:
    RESULTS.mkdir(exist_ok=True)
    PROC.mkdir(parents=True, exist_ok=True)
    detector = joblib.load(ROOT / "models" / "text_coercion.joblib")
    coercive, benign = text_pools(seed)
    print(f"[*] conversation text pools (held out from detector training): "
          f"{len(coercive):,} coercive / {len(benign):,} benign")

    t0 = time.perf_counter()
    sim = Simulator(seed=seed)
    out = sim.run(detector, coercive, benign)
    print(f"[+] simulated in {time.perf_counter()-t0:.1f}s")
    for k, v in out.meta.items():
        if k != "assumptions_used":
            print(f"    {k}: {v}")

    t0 = time.perf_counter()
    feat = build_payment_features(out.payments)
    feat = build_conversation_features(feat, out.conversations)
    print(f"[+] features in {time.perf_counter()-t0:.1f}s -> {feat.shape}")
    assert_no_leakage([c for c in feat.columns if c not in
                       {"payment_id", "customer_id", "t_hours", "amount", "payee_id", "is_scam"}])
    print("[+] leakage check passed")

    # ---- C1: amounts must overlap -------------------------------------------
    from scipy.stats import ks_2samp
    p = out.payments
    scam_amt = p.loc[p.is_scam == 1, "amount"].to_numpy()
    # compare against legitimate payments in the SAME upper tail, per customer
    legit = p[p.is_scam == 0]
    cut = legit.groupby("customer_id")["amount"].transform(lambda s: s.quantile(0.90))
    legit_large = legit.loc[legit["amount"] >= cut, "amount"].to_numpy()
    ks = ks_2samp(scam_amt, legit_large)
    ov = {
        "scam_median": float(np.median(scam_amt)),
        "legit_large_median": float(np.median(legit_large)),
        "scam_p05": float(np.percentile(scam_amt, 5)),
        "scam_p95": float(np.percentile(scam_amt, 95)),
        "legit_large_p05": float(np.percentile(legit_large, 5)),
        "legit_large_p95": float(np.percentile(legit_large, 95)),
        "ks_statistic": float(ks.statistic),
        "ks_pvalue": float(ks.pvalue),
        "amount_alone_roc_auc": None,
    }
    from sklearn.metrics import roc_auc_score
    ov["amount_alone_roc_auc"] = float(roc_auc_score(p.is_scam, p.amount))
    print(f"\n[C1] amount overlap: scam median Rs{ov['scam_median']:,.0f} vs "
          f"legit-large median Rs{ov['legit_large_median']:,.0f}")
    print(f"     amount ALONE ROC-AUC = {ov['amount_alone_roc_auc']:.4f} "
          f"(near 0.5 would be ideal; the old generator scored ~1.0)")

    # ---- tripwire: payment-only model --------------------------------------
    tr, va, te = temporal_split(feat)
    print(f"\n[*] temporal split: train {len(tr):,} ({tr.is_scam.sum()} scams) "
          f"val {len(va):,} ({va.is_scam.sum()}) test {len(te):,} ({te.is_scam.sum()})")
    import xgboost as xgb
    from sklearn.metrics import average_precision_score
    X = list(PAYMENT_FEATURES)
    m = xgb.XGBClassifier(n_estimators=400, max_depth=5, learning_rate=0.05,
                          subsample=0.9, colsample_bytree=0.9, reg_lambda=2.0,
                          eval_metric="aucpr", random_state=seed, n_jobs=4)
    pos = max(1, int(tr.is_scam.sum())); neg = len(tr) - pos
    m.set_params(scale_pos_weight=neg / pos)
    m.fit(tr[X], tr.is_scam)
    pa = float(average_precision_score(te.is_scam, m.predict_proba(te[X])[:, 1]))
    base = float(te.is_scam.mean())
    print(f"\n[TRIPWIRE] payment-only PR-AUC on test = {pa:.4f}  (base rate {base:.4f})")
    status = "OK" if pa <= TRIPWIRE_PR_AUC else "TRIPPED"
    print(f"[TRIPWIRE] threshold {TRIPWIRE_PR_AUC} -> {status}")
    if pa > TRIPWIRE_PR_AUC:
        print("[TRIPWIRE] The generator is too easy or something leaks. "
              "Investigate BEFORE reporting any fusion gain.")

    feat.to_parquet(PROC / f"features_seed{seed}.parquet", index=False)
    out.payments.to_parquet(PROC / f"payments_seed{seed}.parquet", index=False)
    out.conversations.to_parquet(PROC / f"conversations_seed{seed}.parquet", index=False)
    (ROOT / "docs" / "SIMULATOR_ASSUMPTIONS.md").write_text(assumptions_markdown(), encoding="utf-8")

    rep = {
        "seed": seed, "meta": out.meta, "amount_overlap_C1": ov,
        "tripwire": {"payment_only_pr_auc": pa, "threshold": TRIPWIRE_PR_AUC,
                     "status": status, "test_base_rate": base},
        "split_sizes": {"train": len(tr), "val": len(va), "test": len(te),
                        "train_scams": int(tr.is_scam.sum()),
                        "val_scams": int(va.is_scam.sum()),
                        "test_scams": int(te.is_scam.sum())},
    }
    (RESULTS / "simulator.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    print(f"\n[saved] {PROC}/features_seed{seed}.parquet, {RESULTS/'simulator.json'}")
    return 0 if pa <= TRIPWIRE_PR_AUC else 2


if __name__ == "__main__":
    raise SystemExit(main(seed=int(sys.argv[1]) if len(sys.argv) > 1 else 0))
