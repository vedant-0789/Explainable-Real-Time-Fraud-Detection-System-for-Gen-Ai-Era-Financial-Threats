"""The on-device coercion detector.

DESIGN CONSTRAINT THAT DRIVES EVERYTHING HERE
---------------------------------------------
This model must run inside the user's browser/handset, because the privacy claim
of AegisX is that the transcript never leaves the device. That rules out a
server round-trip and makes model size and portability first-class concerns.

So the model is a calibrated linear model over character and word n-grams:
  * It is ~1 MB as JSON and scores a transcript window in well under a
    millisecond in JavaScript.
  * It is EXACTLY reproducible in TypeScript -- we ship the vocabulary, the IDF
    vector and the coefficients, and `tests/test_parity.py` asserts the
    TypeScript implementation agrees with scikit-learn to 1e-6. A model you
    cannot reproduce on the client is a model whose privacy claim you cannot
    audit.
  * Every prediction is attributable to specific n-grams, which is what lets us
    highlight the risky phrases in the UI without a second explainer model.

A transformer (MuRIL, XLM-R) would very likely score higher. We did not use one
because (a) it cannot be shipped and audited in-browser at this size, and (b) we
could not have trained, quantised and verified one inside this project's time
budget. This is a stated limitation, not a claim that linear is better.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"

WORD_RE = re.compile(r"(?u)\b\w\w+\b")


# Vocabulary caps. Chosen so the WHOLE model fits in a browser payload and no
# pruning is needed: the model that runs on the device is then bit-for-bit the
# model that was measured offline, and `pruned_below_abs_coef` is 0.
#
# We tried the other way round first -- train big, prune on export -- and
# measured it: pruning 100k features to 10k barely moved PR-AUC (ranking is
# robust) but moved individual SCORES by up to 0.52. Since the score feeds a
# cost-sensitive policy that compares it against rupee thresholds, per-score
# fidelity is what matters, not ranking. See results/browser_export.json.
def build_pipeline(seed: int = 0, max_word: int = 15_000, max_char: int = 25_000) -> Pipeline:
    """word(1,2) + char_wb(3,5) TF-IDF -> L2 logistic regression.

    char_wb is what makes Hinglish work: 'turant', 'turnt', 'turantt' share
    n-grams, and transliterated Hindi has no stable spelling to tokenise.
    """
    word = TfidfVectorizer(
        analyzer="word", ngram_range=(1, 2), lowercase=True,
        token_pattern=r"(?u)\b\w\w+\b", min_df=2, max_features=max_word,
        sublinear_tf=True, norm=None, use_idf=True, smooth_idf=True,
    )
    char = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), lowercase=True,
        min_df=3, max_features=max_char,
        sublinear_tf=True, norm=None, use_idf=True, smooth_idf=True,
    )
    # norm=None on each block, then a single global L2 over the concatenation --
    # this is the arrangement we can reproduce exactly in TypeScript.
    from sklearn.preprocessing import Normalizer
    return Pipeline([
        ("feats", FeatureUnion([("word", word), ("char", char)])),
        ("norm", Normalizer(norm="l2")),
        ("clf", LogisticRegression(
            alpha=0.25, max_iter=3000, class_weight="balanced",
            solver="lbfgs", random_state=seed,
        )),
    ])


@dataclass
class TextModelReport:
    pr_auc: float
    roc_auc: float
    brier: float
    ece: float
    recall_at_fpr: dict[str, float]
    per_source: dict[str, dict[str, Any]]
    probe: dict[str, Any]
    n_train: int
    n_test: int
    n_features: int

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def expected_calibration_error(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0.0, 1.0, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    ece = 0.0
    for b in range(bins):
        m = idx == b
        if not m.any():
            continue
        ece += (m.sum() / len(p)) * abs(p[m].mean() - y[m].mean())
    return float(ece)


def recall_at_fpr(y: np.ndarray, p: np.ndarray, fprs=(0.001, 0.005, 0.01, 0.05)) -> dict[str, float]:
    from sklearn.metrics import roc_curve
    fpr, tpr, _ = roc_curve(y, p)
    return {f"fpr_{f:g}": float(np.interp(f, fpr, tpr)) for f in fprs}


def evaluate(pipe: Pipeline, test: pd.DataFrame) -> TextModelReport:
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

    probe_mask = test["source"].str.startswith("authored_hn")
    main = test[~probe_mask]
    y = main["coercion"].to_numpy()
    p = pipe.predict_proba(main["text"].tolist())[:, 1]

    per_source: dict[str, dict[str, Any]] = {}
    for src, g in main.groupby("source"):
        yy = g["coercion"].to_numpy()
        pp = pipe.predict_proba(g["text"].tolist())[:, 1]
        entry: dict[str, Any] = {"n": int(len(g)), "coercive": int(yy.sum())}
        if 0 < yy.sum() < len(yy):
            entry["pr_auc"] = float(average_precision_score(yy, pp))
            entry["roc_auc"] = float(roc_auc_score(yy, pp))
        else:
            entry["note"] = "single-class slice; ranking metrics undefined"
            entry["mean_score"] = float(pp.mean())
        per_source[str(src)] = entry

    probe: dict[str, Any] = {}
    if probe_mask.any():
        pr = test[probe_mask]
        pp = pipe.predict_proba(pr["text"].tolist())[:, 1]
        probe["n"] = int(len(pr))
        probe["mean_score"] = float(pp.mean())
        probe["false_alarm_rate_at_0.5"] = float((pp >= 0.5).mean())
        probe["worst_offenders"] = [
            {"text": t[:160], "score": round(float(s), 4), "group": g.split(":", 1)[1]}
            for t, s, g in sorted(zip(pr["text"], pp, pr["source"]), key=lambda r: -r[1])[:8]
        ]
        by_group: dict[str, dict[str, float]] = {}
        for grp, g in pr.groupby("source"):
            gp = pipe.predict_proba(g["text"].tolist())[:, 1]
            by_group[str(grp).split(":", 1)[1]] = {
                "n": int(len(g)), "mean_score": round(float(gp.mean()), 4),
                "false_alarm_at_0.5": round(float((gp >= 0.5).mean()), 4),
            }
        probe["by_group"] = by_group

    n_features = len(pipe.named_steps["feats"].get_feature_names_out())
    return TextModelReport(
        pr_auc=float(average_precision_score(y, p)),
        roc_auc=float(roc_auc_score(y, p)),
        brier=float(brier_score_loss(y, p)),
        ece=expected_calibration_error(y, p),
        recall_at_fpr=recall_at_fpr(y, p),
        per_source=per_source,
        probe=probe,
        n_train=0, n_test=int(len(main)), n_features=int(n_features),
    )


# --------------------------------------------------------------------------
# Export for in-browser inference
# --------------------------------------------------------------------------

def export_for_browser(pipe: Pipeline, out: Path, top_k: int | None = 120_000) -> dict:
    """Write the exact weights the TypeScript detector loads.

    We prune features whose |coef| is negligible: they cannot change a decision
    but they dominate the payload. The pruning threshold is recorded so the
    parity test knows how much disagreement to tolerate.
    """
    union: FeatureUnion = pipe.named_steps["feats"]
    clf: LogisticRegression = pipe.named_steps["clf"]
    coef = clf.coef_[0]
    blocks = []
    offset = 0
    for name, vec in union.transformer_list:
        vocab = vec.vocabulary_
        idf = vec.idf_
        n = len(vocab)
        blocks.append({"name": name, "vec": vec, "vocab": vocab, "idf": idf,
                       "offset": offset, "n": n})
        offset += n

    keep_mask = np.ones_like(coef, dtype=bool)
    if top_k is not None and top_k < len(coef):
        thresh = np.sort(np.abs(coef))[-top_k]
        keep_mask = np.abs(coef) >= thresh

    payload: dict[str, Any] = {
        "format": "aegisx-linear-tfidf/1",
        "note": "word(1,2)+char_wb(3,5) sublinear tf-idf, per-block norm=None, "
                "global L2 over the concatenation, then logistic regression.",
        "intercept": float(clf.intercept_[0]),
        "pruned_below_abs_coef": float(np.abs(coef[~keep_mask]).max()) if (~keep_mask).any() else 0.0,
        "blocks": [],
    }
    for b in blocks:
        vec = b["vec"]
        terms, idfs, coefs = [], [], []
        for term, j in b["vocab"].items():
            gi = b["offset"] + j
            if not keep_mask[gi]:
                continue
            terms.append(term)
            idfs.append(float(b["idf"][j]))
            coefs.append(float(coef[gi]))
        payload["blocks"].append({
            "name": b["name"],
            "analyzer": vec.analyzer,
            "ngram_range": list(vec.ngram_range),
            "sublinear_tf": bool(vec.sublinear_tf),
            "terms": terms, "idf": idfs, "coef": coefs,
            "n_total_in_block": int(b["n"]),
            "n_kept": len(terms),
        })
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return {
        "path": str(out),
        "bytes": out.stat().st_size,
        "kept": sum(b["n_kept"] for b in payload["blocks"]),
        "total": int(len(coef)),
    }


def top_signal_terms(pipe: Pipeline, k: int = 25) -> dict[str, list]:
    union: FeatureUnion = pipe.named_steps["feats"]
    names = union.get_feature_names_out()
    coef = pipe.named_steps["clf"].coef_[0]
    order = np.argsort(coef)
    return {
        "most_coercive": [(str(names[i]), round(float(coef[i]), 3)) for i in order[::-1][:k]],
        "most_benign": [(str(names[i]), round(float(coef[i]), 3)) for i in order[:k]],
    }
