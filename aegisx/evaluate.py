"""Metrics, bootstrap confidence intervals, and paired significance tests.

Fraud test folds are small in the positive class -- a few hundred scams -- so a
point estimate of PR-AUC is nearly meaningless on its own. Everything here is
reported with a 95% bootstrap interval, and model-vs-model claims go through a
PAIRED test on the same resamples, because the models are scored on identical
rows and an unpaired test would throw away that structure and understate
significance.
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve


def recall_at_fpr(y, p, fprs=(0.0001, 0.001, 0.005, 0.01)) -> dict[str, float]:
    y = np.asarray(y); p = np.asarray(p)
    if y.sum() == 0 or y.sum() == len(y):
        return {f"recall_at_fpr_{f:g}": float("nan") for f in fprs}
    fpr, tpr, _ = roc_curve(y, p)
    return {f"recall_at_fpr_{f:g}": float(np.interp(f, fpr, tpr)) for f in fprs}


def precision_at_k(y, p, ks=(100, 500, 1000)) -> dict[str, float]:
    y = np.asarray(y); p = np.asarray(p)
    out = {}
    order = np.argsort(-p)
    for k in ks:
        k = min(k, len(y))
        out[f"precision_at_{k}"] = float(y[order[:k]].mean())
    return out


def ece(y, p, bins: int = 15) -> float:
    y = np.asarray(y, dtype=float); p = np.asarray(p, dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    e = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            e += (m.sum() / len(p)) * abs(p[m].mean() - y[m].mean())
    return float(e)


def core_metrics(y, p) -> dict:
    y = np.asarray(y); p = np.asarray(p)
    out = {
        "pr_auc": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "ece": ece(y, p),
        "base_rate": float(y.mean()),
    }
    out.update(recall_at_fpr(y, p))
    out.update(precision_at_k(y, p))
    return out


def bootstrap_ci(y, p, metric="pr_auc", n_boot: int = 400, seed: int = 0,
                 alpha: float = 0.05) -> dict:
    """Stratified bootstrap: resample positives and negatives separately so
    every resample keeps the base rate. Resampling the pooled rows would
    occasionally produce folds with almost no positives and inflate the interval."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y); p = np.asarray(p)
    pos = np.flatnonzero(y == 1); neg = np.flatnonzero(y == 0)
    fn = {"pr_auc": average_precision_score, "roc_auc": roc_auc_score}[metric]
    vals = []
    for _ in range(n_boot):
        i = np.concatenate([rng.choice(pos, len(pos), replace=True),
                            rng.choice(neg, len(neg), replace=True)])
        try:
            vals.append(fn(y[i], p[i]))
        except ValueError:
            continue
    vals = np.array(vals)
    return {"mean": float(vals.mean()), "lo": float(np.quantile(vals, alpha / 2)),
            "hi": float(np.quantile(vals, 1 - alpha / 2)), "n_boot": int(len(vals))}


def paired_bootstrap_test(y, p_a, p_b, metric="pr_auc", n_boot: int = 2000,
                          seed: int = 0) -> dict:
    """Is model B better than model A on the same rows?

    Paired: each resample scores BOTH models on the same indices, and we take
    the distribution of the DIFFERENCE. The p-value is two-sided and is the
    proportion of resamples where the difference changes sign relative to the
    observed one -- i.e. an achieved significance level, with no normality
    assumption.
    """
    rng = np.random.default_rng(seed)
    y = np.asarray(y); p_a = np.asarray(p_a); p_b = np.asarray(p_b)
    fn = {"pr_auc": average_precision_score, "roc_auc": roc_auc_score}[metric]
    obs = float(fn(y, p_b) - fn(y, p_a))
    pos = np.flatnonzero(y == 1); neg = np.flatnonzero(y == 0)
    diffs = []
    for _ in range(n_boot):
        i = np.concatenate([rng.choice(pos, len(pos), replace=True),
                            rng.choice(neg, len(neg), replace=True)])
        try:
            diffs.append(fn(y[i], p_b[i]) - fn(y[i], p_a[i]))
        except ValueError:
            continue
    d = np.array(diffs)
    p_two = float(2 * min((d <= 0).mean(), (d >= 0).mean()))
    return {"observed_delta": obs, "ci_lo": float(np.quantile(d, 0.025)),
            "ci_hi": float(np.quantile(d, 0.975)),
            "p_value": min(1.0, p_two), "n_boot": int(len(d))}


def holm_bonferroni(pvals: dict[str, float], alpha: float = 0.05) -> dict[str, dict]:
    """Holm correction across a family of comparisons.

    Needed because we compare our model against several baselines; testing each
    at 0.05 would make a spurious win likely by construction.
    """
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out, prev_reject = {}, True
    for i, (k, p) in enumerate(items):
        thr = alpha / (m - i)
        rej = bool(p <= thr and prev_reject)
        prev_reject = rej
        out[k] = {"p_value": p, "holm_threshold": thr, "significant": rej}
    return out
