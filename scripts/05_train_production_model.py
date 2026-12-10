"""Train the model the API serves, and write its model card.

Trained on train+validation of seed 0 and evaluated once on the untouched test
fold, so the number in the model card is an honest held-out number rather than
the best of the experiment grid.
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aegisx.evaluate import bootstrap_ci, core_metrics  # noqa: E402
from aegisx.features import (  # noqa: E402
    CONVERSATION_FEATURES, PAYMENT_FEATURES, FusionConfig, assert_no_leakage,
    build_conversation_features, build_payment_features, temporal_split,
)
from aegisx.models import _xgb  # noqa: E402
from aegisx.simulator import ASSUMPTIONS, Simulator  # noqa: E402

MODELS = ROOT / "models"
RESULTS = ROOT / "results"
SEED = 0


def git_rev() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"],
                                       cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def main() -> int:
    MODELS.mkdir(exist_ok=True)
    detector = joblib.load(MODELS / "text_coercion.joblib")

    tau = 90.0
    exp = RESULTS / "experiments.json"
    if exp.exists():
        tau = float(json.loads(exp.read_text(encoding="utf-8"))["protocol"]["tau_minutes"])
    cfg = FusionConfig(tau_minutes=tau)
    print(f"[*] tau = {tau} min")

    from aegisx.data.text_corpus import build_corpus, split_corpus
    df, _ = build_corpus(augment_benign=True)
    _, _, te_txt = split_corpus(df, seed=0)
    coercive = te_txt.loc[te_txt.coercion == 1, "text"].astype(str).tolist()
    benign = te_txt.loc[te_txt.coercion == 0, "text"].astype(str).tolist()

    out = Simulator(seed=SEED).run(detector, coercive, benign)
    feat = build_conversation_features(build_payment_features(out.payments),
                                      out.conversations, cfg)
    tr, va, te = temporal_split(feat)
    fit = __import__("pandas").concat([tr, va], ignore_index=True)

    cols = list(PAYMENT_FEATURES) + list(CONVERSATION_FEATURES)
    assert_no_leakage(cols)
    pos = max(1, int(fit.is_scam.sum())); spw = (len(fit) - pos) / pos
    m = _xgb(SEED, spw)
    t0 = time.perf_counter()
    m.fit(fit[cols], fit.is_scam)
    fit_s = time.perf_counter() - t0

    p = m.predict_proba(te[cols])[:, 1]
    mm = core_metrics(te.is_scam.to_numpy(), p)
    ci = bootstrap_ci(te.is_scam.to_numpy(), p, "pr_auc", n_boot=600, seed=3)

    bg = fit[cols].sample(min(2000, len(fit)), random_state=0)
    joblib.dump({"model": m, "feature_cols": cols, "tau_minutes": tau,
                 "background": bg}, MODELS / "fusion_model.joblib")

    ts = []
    row = te[cols].iloc[[0]]
    for _ in range(5):
        m.predict_proba(row)
    for _ in range(300):
        t = time.perf_counter(); m.predict_proba(row); ts.append((time.perf_counter() - t) * 1000)

    card = {
        "name": "AegisX fused scam-payment risk model",
        "version": "0.1.0",
        "git_revision": git_rev(),
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "intended_use": (
            "RESEARCH PROTOTYPE ONLY. Scores a pre-authorisation payment for "
            "authorised-push-payment scam risk, using payment behaviour plus a "
            "privacy-preserving conversation envelope. It must not be used to "
            "authorise or block real money."
        ),
        "out_of_scope": [
            "card-not-present or merchant fraud (different mechanism entirely)",
            "any population other than the simulated one",
            "deciding on a customer without human review",
        ],
        "algorithm": "XGBoost gradient boosting, 600 trees, depth 5",
        # tau is THE hyperparameter of this model -- it sets how fast
        # conversation evidence decays, and it is the one number an examiner
        # will ask how we chose. A card that omits it cannot be checked
        # against the model it claims to describe, which is exactly how the
        # served model and the recorded experiment silently disagreed once.
        "tau_minutes": tau,
        "tau_selected_by": (
            "validation sweep in scripts/04_experiments.py, seed 0, frozen "
            "before touching the test split"
        ),
        "n_features": len(cols),
        "features": {"payment": list(PAYMENT_FEATURES),
                     "conversation": list(CONVERSATION_FEATURES)},
        "training_data": (
            "Simulated. No public dataset pairs scam conversations with the "
            "resulting payments. Conversation risk scores are real outputs of "
            "the trained text detector on real corpus text; the LINKAGE between "
            "conversation and payment is simulated. See "
            "docs/SIMULATOR_ASSUMPTIONS.md."
        ),
        "simulator_assumptions": {k: v["value"] for k, v in ASSUMPTIONS.items()},
        "evaluation": {
            "protocol": "temporal 60/20/20; trained on train+val, scored once on test",
            "n_train": int(len(fit)), "n_test": int(len(te)),
            "n_test_scams": int(te.is_scam.sum()),
            "metrics": mm, "pr_auc_bootstrap_ci95": ci,
        },
        "latency_ms": {"p50": round(float(np.percentile(ts, 50)), 3),
                       "p95": round(float(np.percentile(ts, 95)), 3)},
        "fit_seconds": round(fit_s, 2),
        "known_limitations": [
            "Trained on simulated linkage; absolute numbers do not transfer to a real bank.",
            "The conversation detector is a linear n-gram model on SMS-style text, "
            "evaluated on corpora that are partly LLM-generated.",
            "The text detector still false-alarms on ~14% of author-written hard negatives.",
            "Tactic labels come from hand-written rules, not from learned ground truth.",
            "Cost matrix in aegisx/policy.py is entirely assumed.",
        ],
        "ethical_notes": [
            "Older customers are modelled as more susceptible; the model must never "
            "use age as a feature, and it does not.",
            "A hold on a genuine payment is a real harm. False holds per 1,000 "
            "genuine customers is reported alongside every recall figure.",
        ],
        "environment": {"python": platform.python_version(),
                        "platform": platform.platform()},
    }
    (MODELS / "MODEL_CARD.json").write_text(json.dumps(card, indent=2, default=str), encoding="utf-8")
    (ROOT / "docs" / "MODEL_CARD.md").write_text(_card_md(card), encoding="utf-8")

    print(f"[+] PR-AUC {mm['pr_auc']:.4f} (95% CI {ci['lo']:.4f}-{ci['hi']:.4f}) "
          f"| R@0.1%FPR {mm['recall_at_fpr_0.001']:.4f}")
    print(f"[+] latency p50 {card['latency_ms']['p50']}ms p95 {card['latency_ms']['p95']}ms")
    print(f"[saved] {MODELS/'fusion_model.joblib'}, {MODELS/'MODEL_CARD.json'}, docs/MODEL_CARD.md")
    return 0


def _card_md(c: dict) -> str:
    L = [f"# Model card -- {c['name']}", "",
         f"**Version** {c['version']} · **Git** `{c['git_revision']}` · **Created** {c['created_utc']}",
         "", "> **RESEARCH PROTOTYPE.** This model must not be used to authorise or block real money.",
         "", "## Intended use", c["intended_use"], "", "## Out of scope"]
    L += [f"- {x}" for x in c["out_of_scope"]]
    L += ["", "## Algorithm", c["algorithm"], "", "## Training data", c["training_data"],
          "", "## Evaluation", "",
          f"Protocol: {c['evaluation']['protocol']}", "",
          "| metric | value |", "|---|---|"]
    m = c["evaluation"]["metrics"]
    for k in ("pr_auc", "roc_auc", "base_rate", "recall_at_fpr_0.001",
              "recall_at_fpr_0.01", "ece"):
        if k in m:
            L.append(f"| {k} | {m[k]:.4f} |")
    ci = c["evaluation"]["pr_auc_bootstrap_ci95"]
    L.append(f"| PR-AUC 95% CI | {ci['lo']:.4f} – {ci['hi']:.4f} |")
    L.append(f"| test rows / scams | {c['evaluation']['n_test']:,} / {c['evaluation']['n_test_scams']} |")
    L.append(f"| latency p50 / p95 (ms) | {c['latency_ms']['p50']} / {c['latency_ms']['p95']} |")
    L += ["", "## Known limitations"] + [f"- {x}" for x in c["known_limitations"]]
    L += ["", "## Ethical notes"] + [f"- {x}" for x in c["ethical_notes"]]
    L += ["", "## Simulator assumptions", "",
          "See [SIMULATOR_ASSUMPTIONS.md](SIMULATOR_ASSUMPTIONS.md) for the basis of each.", ""]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
