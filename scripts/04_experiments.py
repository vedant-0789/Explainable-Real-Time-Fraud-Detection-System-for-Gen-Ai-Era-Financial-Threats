"""The experiment grid. Every number in the paper and the UI comes from here.

Protocol, fixed before looking at any result:
  * temporal split 60/20/20 on every seed; no random splits anywhere.
  * tau (conversation evidence half-life) fitted on the VALIDATION fold of
    seed 0 only, then frozen for every seed and every model.
  * 5 seeds; each seed re-runs the whole simulator, so the interval covers
    simulator variance, not just model variance.
  * our model is `feature_fusion`; it is compared against every baseline with a
    PAIRED bootstrap test and a Holm correction across the family.
  * rupee figures are re-priored to a stated real-world base rate first.

Research questions answered here:
  RQ-a  does conversation context improve scam recall at fixed FPR?   -> fusion vs payment-only
  RQ-b  how does the gain change under partial observability?         -> observability sweep
  RQ-c  what does sharing a score instead of text cost?               -> privacy ablation
  RQ-e  are the explanations faithful?                                -> scripts/07_faithfulness.py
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

from aegisx.evaluate import (  # noqa: E402
    bootstrap_ci, core_metrics, holm_bonferroni, paired_bootstrap_test,
)
from aegisx.features import (  # noqa: E402
    CONVERSATION_FEATURES, PAYMENT_FEATURES, FusionConfig, assert_no_leakage,
    build_conversation_features, build_payment_features, temporal_split,
)
from aegisx.models import ScamRuleBaselineV0, fit_tau, spec_table  # noqa: E402
from aegisx.policy import CostModel, evaluate_policy, prior_shift  # noqa: E402
from aegisx.simulator import Simulator  # noqa: E402

RESULTS = ROOT / "results"
SEEDS = (0, 1, 2, 3, 4)
REAL_BASE_RATE = 2e-4   # stated assumption for money figures; swept in 06_policy.py
OBSERVABILITY_GRID = (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)
OURS = "feature_fusion"


def _pools(seed: int):
    from aegisx.data.text_corpus import build_corpus, split_corpus
    df, _ = build_corpus(augment_benign=True)
    _, _, te = split_corpus(df, seed=0)
    return (te.loc[te.coercion == 1, "text"].astype(str).tolist(),
            te.loc[te.coercion == 0, "text"].astype(str).tolist())


# Simulating is the expensive step and the ablations reuse the same seeds, so
# results are cached. Only the seeds the ablations need are retained, because a
# full run holds ~1.4M conversation rows per seed.
_SIM_CACHE: dict[int, tuple] = {}
_CACHE_SEEDS = set(SEEDS[:3])


def simulate(seed: int, detector):
    if seed in _SIM_CACHE:
        return _SIM_CACHE[seed]
    coercive, benign = _pools(seed)
    out = Simulator(seed=seed).run(detector, coercive, benign)
    base = build_payment_features(out.payments)
    if seed in _CACHE_SEEDS:
        _SIM_CACHE[seed] = (out, base)
    return out, base


def fit_and_score(spec, tr, va, te, cols):
    m = spec.builder()
    cols = [c for c in cols if c in tr.columns]
    assert_no_leakage(cols)
    if spec.name == "conv_score_only":
        m.fit(tr[["conv_score"]], tr.is_scam)
        return m, m.predict_proba(te[["conv_score"]])[:, 1]
    if spec.name in ("late_fusion", "gated_fusion"):
        m.fit(tr, tr.is_scam)
        return m, m.predict_proba(te)[:, 1]
    m.fit(tr[cols], tr.is_scam)
    return m, m.predict_proba(te[cols])[:, 1]


def main() -> int:
    RESULTS.mkdir(exist_ok=True)
    detector = joblib.load(ROOT / "models" / "text_coercion.joblib")
    t_start = time.perf_counter()

    # ---- tau, fitted once on seed 0 validation ----------------------------
    print("[1/5] fitting tau on seed-0 validation")
    out0, base0 = simulate(SEEDS[0], detector)
    tr0, va0, te0 = temporal_split(base0)
    tau_rep = fit_tau(tr0, va0, out0.conversations)
    TAU = float(tau_rep["chosen_tau_minutes"])
    print(f"      tau = {TAU} min (val PR-AUC {tau_rep['val_pr_auc']})")
    cfg = FusionConfig(tau_minutes=TAU)

    all_cols = list(PAYMENT_FEATURES) + list(CONVERSATION_FEATURES)
    per_seed: dict[int, dict] = {}
    preds_by_seed: dict[int, dict[str, np.ndarray]] = {}
    ytest_by_seed: dict[int, np.ndarray] = {}
    amt_by_seed: dict[int, np.ndarray] = {}

    # ---- main grid --------------------------------------------------------
    for si, seed in enumerate(SEEDS):
        print(f"\n[2/5] seed {seed} ({si+1}/{len(SEEDS)})")
        out, base = simulate(seed, detector)
        feat = build_conversation_features(base, out.conversations, cfg)
        tr, va, te = temporal_split(feat)
        pos = max(1, int(tr.is_scam.sum())); spw = (len(tr) - pos) / pos
        print(f"      train {len(tr):,} ({pos} scams) test {len(te):,} ({int(te.is_scam.sum())} scams)")

        seed_res, preds = {}, {}
        for spec in spec_table(seed, spw):
            t0 = time.perf_counter()
            _, p = fit_and_score(spec, tr, va, te, list(spec.features))
            mm = core_metrics(te.is_scam.to_numpy(), p)
            mm["fit_seconds"] = round(time.perf_counter() - t0, 1)
            mm["uses"] = spec.uses
            seed_res[spec.name] = mm
            preds[spec.name] = p
            print(f"      {spec.name:18s} PR-AUC {mm['pr_auc']:.4f}  "
                  f"R@0.1%FPR {mm['recall_at_fpr_0.001']:.4f}  ({mm['fit_seconds']}s)")

        # v0 keyword baseline, scored on the conversation text it needs
        kw = ScamRuleBaselineV0()
        conv = out.conversations
        latest = {}
        for cid, g in conv[conv.observed == 1].groupby("customer_id"):
            latest[cid] = g.sort_values("t_hours")[["t_hours", "text_ref"]].to_numpy()
        kw_scores = np.zeros(len(te))
        for i, (cid, tp) in enumerate(zip(te.customer_id.to_numpy(), te.t_hours.to_numpy())):
            rec = latest.get(cid)
            if rec is None:
                continue
            m = rec[:, 0] < tp
            if m.any():
                kw_scores[i] = kw.score_text(str(rec[m][-1, 1]))
        seed_res["keyword_rules_v0"] = core_metrics(te.is_scam.to_numpy(), kw_scores)
        seed_res["keyword_rules_v0"]["uses"] = "conversation_text"
        preds["keyword_rules_v0"] = kw_scores
        print(f"      {'keyword_rules_v0':18s} PR-AUC {seed_res['keyword_rules_v0']['pr_auc']:.4f}")

        per_seed[seed] = seed_res
        preds_by_seed[seed] = preds
        ytest_by_seed[seed] = te.is_scam.to_numpy()
        amt_by_seed[seed] = te.amount.to_numpy()

    # ---- aggregate across seeds ------------------------------------------
    print("\n[3/5] aggregating across seeds")
    names = sorted(per_seed[SEEDS[0]].keys())
    agg = {}
    for nm in names:
        for metric in ("pr_auc", "roc_auc", "recall_at_fpr_0.001", "recall_at_fpr_0.01", "ece"):
            vals = np.array([per_seed[s][nm][metric] for s in SEEDS], dtype=float)
            agg.setdefault(nm, {})[metric] = {
                "mean": float(np.nanmean(vals)),
                "std": float(np.nanstd(vals, ddof=1)) if len(vals) > 1 else 0.0,
                "ci95_lo": float(np.nanmean(vals) - 1.96 * np.nanstd(vals, ddof=1) / np.sqrt(len(vals))),
                "ci95_hi": float(np.nanmean(vals) + 1.96 * np.nanstd(vals, ddof=1) / np.sqrt(len(vals))),
                "per_seed": [round(float(v), 5) for v in vals],
            }
        agg[nm]["uses"] = per_seed[SEEDS[0]][nm]["uses"]

    # ---- significance: ours vs every baseline, paired, Holm --------------
    print("[4/5] paired significance tests (pooled over seeds)")
    y_pool = np.concatenate([ytest_by_seed[s] for s in SEEDS])
    pool = {nm: np.concatenate([preds_by_seed[s][nm] for s in SEEDS]) for nm in names}
    tests, pvals = {}, {}
    for nm in names:
        if nm == OURS:
            continue
        t = paired_bootstrap_test(y_pool, pool[nm], pool[OURS], "pr_auc", n_boot=1500, seed=7)
        tests[f"{OURS}_vs_{nm}"] = t
        pvals[f"{OURS}_vs_{nm}"] = t["p_value"]
        print(f"      vs {nm:18s} dPR-AUC {t['observed_delta']:+.4f} "
              f"[{t['ci_lo']:+.4f},{t['ci_hi']:+.4f}] p={t['p_value']:.4f}")
    holm = holm_bonferroni(pvals)

    ci_pooled = {nm: bootstrap_ci(y_pool, pool[nm], "pr_auc", n_boot=600, seed=11)
                 for nm in names}

    # ---- RQ-b: partial observability -------------------------------------
    print("[5/5] ablations")
    obs_rows = []
    for obs in OBSERVABILITY_GRID:
        prs = []
        for seed in SEEDS[:3]:
            out, base = simulate(seed, detector)
            feat = build_conversation_features(
                base, out.conversations, cfg, observability=obs,
                rng=np.random.default_rng(1000 + seed))
            tr, va, te = temporal_split(feat)
            pos = max(1, int(tr.is_scam.sum())); spw = (len(tr) - pos) / pos
            spec = [s for s in spec_table(seed, spw) if s.name == OURS][0]
            _, p = fit_and_score(spec, tr, va, te, all_cols)
            prs.append(core_metrics(te.is_scam.to_numpy(), p))
        obs_rows.append({
            "observability": obs,
            "pr_auc_mean": float(np.mean([r["pr_auc"] for r in prs])),
            "pr_auc_std": float(np.std([r["pr_auc"] for r in prs], ddof=1)),
            "recall_at_fpr_0.001_mean": float(np.mean([r["recall_at_fpr_0.001"] for r in prs])),
        })
        print(f"      observability {obs:4.2f} -> PR-AUC {obs_rows[-1]['pr_auc_mean']:.4f}")

    # ---- RQ-c: privacy cost (score+tactics envelope vs fuller disclosure) --
    priv_rows = []
    for share_only, label in ((True, "envelope_score_and_strongest_tactics"),
                              (False, "fuller_disclosure_all_window_tactics")):
        prs = []
        for seed in SEEDS[:3]:
            out, base = simulate(seed, detector)
            feat = build_conversation_features(base, out.conversations, cfg,
                                               share_score_only=share_only)
            tr, va, te = temporal_split(feat)
            pos = max(1, int(tr.is_scam.sum())); spw = (len(tr) - pos) / pos
            spec = [s for s in spec_table(seed, spw) if s.name == OURS][0]
            _, p = fit_and_score(spec, tr, va, te, all_cols)
            prs.append(core_metrics(te.is_scam.to_numpy(), p))
        priv_rows.append({
            "disclosure": label, "share_score_only": share_only,
            "pr_auc_mean": float(np.mean([r["pr_auc"] for r in prs])),
            "recall_at_fpr_0.001_mean": float(np.mean([r["recall_at_fpr_0.001"] for r in prs])),
        })
        print(f"      disclosure {label}: PR-AUC {priv_rows[-1]['pr_auc_mean']:.4f}")

    # ---- policy, on re-priored probabilities ------------------------------
    pol = {}
    costs = CostModel()
    for nm in (OURS, "xgb_payment", "conv_score_only", "rules"):
        rows = []
        for seed in SEEDS:
            p_tr_rate = float(ytest_by_seed[seed].mean())
            p_adj = prior_shift(preds_by_seed[seed][nm], p_tr_rate, REAL_BASE_RATE)
            rows.append(evaluate_policy(p_adj, amt_by_seed[seed],
                                        ytest_by_seed[seed], costs))
        pol[nm] = {
            "per_seed": rows,
            "mean_net_benefit": float(np.mean([r["net_benefit"] for r in rows])),
            "mean_scam_value_stopped_pct": float(np.mean([r["scam_value_stopped_pct"] for r in rows])),
            "mean_false_holds_per_1000": float(np.mean([r["false_holds_or_blocks_per_1000_genuine"] for r in rows])),
        }
        print(f"      policy {nm:16s} stopped {pol[nm]['mean_scam_value_stopped_pct']:.1f}% of scam value, "
              f"{pol[nm]['mean_false_holds_per_1000']:.2f} false holds/1000 genuine")

    payload = {
        "protocol": {
            "seeds": list(SEEDS), "split": "temporal 60/20/20",
            "tau_minutes": TAU, "tau_selection": tau_rep,
            "ours": OURS, "real_base_rate_for_money": REAL_BASE_RATE,
            "n_payment_features": len(PAYMENT_FEATURES),
            "n_conversation_features": len(CONVERSATION_FEATURES),
        },
        "per_seed": per_seed,
        "aggregate": agg,
        "pooled_bootstrap_ci_pr_auc": ci_pooled,
        "significance_vs_ours": tests,
        "holm_correction": holm,
        "rq_b_observability": obs_rows,
        "rq_c_privacy": priv_rows,
        "policy": pol,
        "runtime_seconds": round(time.perf_counter() - t_start, 1),
    }
    (RESULTS / "experiments.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"\n[saved] {RESULTS/'experiments.json'} in {payload['runtime_seconds']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
