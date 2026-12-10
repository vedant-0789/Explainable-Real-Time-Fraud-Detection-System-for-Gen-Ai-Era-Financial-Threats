"""The served model must agree with the experiment that chose its settings.

This exists because of a real failure. scripts/04_experiments.py rewrote
results/experiments.json while the pipeline was being run, and
05_train_production_model.py had already read an earlier copy -- so the
deployed model used tau = 15 minutes while the recorded experiment, the paper
tables and the research page all said 150. Every artefact was internally
consistent and the set was wrong. Nothing failed, nothing warned, and the
numbers were reported to a user before anyone noticed.

A model whose hyperparameters do not match the experiment that justified them
is not defensible, whatever its score. These tests make that a build failure.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
RESULTS = ROOT / "results"


def _real_model() -> dict:
    p = MODELS / "fusion_model.joblib"
    if not p.exists():
        pytest.skip("no trained model in this checkout (CI uses a stand-in)")
    import joblib
    d = joblib.load(p)
    if d.get("STAND_IN_FOR_TESTS_ONLY"):
        pytest.skip("stand-in model, not the trained one")
    return d


def _experiments() -> dict:
    p = RESULTS / "experiments.json"
    if not p.exists():
        pytest.skip("scripts/04_experiments.py has not been run")
    return json.loads(p.read_text(encoding="utf-8"))


def test_served_model_tau_matches_the_experiment_that_chose_it():
    model = _real_model()
    exp = _experiments()
    recorded = float(exp["protocol"]["tau_minutes"])
    served = float(model["tau_minutes"])
    assert served == recorded, (
        f"The served model decays conversation evidence with tau={served} min, "
        f"but results/experiments.json selected tau={recorded} min. One of them "
        f"is stale. Re-run scripts/05_train_production_model.py, which reads tau "
        f"from that file."
    )


def test_the_chosen_tau_is_actually_the_best_in_the_sweep():
    """Guards the selection itself, not just agreement between two files."""
    exp = _experiments()
    sel = exp["protocol"].get("tau_selection")
    if not sel:
        pytest.skip("no tau sweep recorded")
    best = max(sel["sweep"], key=lambda r: r["val_pr_auc"])
    assert sel["chosen_tau_minutes"] == best["tau_minutes"], (
        f"tau={sel['chosen_tau_minutes']} was recorded as chosen, but "
        f"tau={best['tau_minutes']} scored higher on validation "
        f"({best['val_pr_auc']} vs {sel['val_pr_auc']})."
    )


def test_model_card_reports_the_served_model():
    card_path = MODELS / "MODEL_CARD.json"
    if not card_path.exists():
        pytest.skip("no model card")
    model = _real_model()
    card = json.loads(card_path.read_text(encoding="utf-8"))
    card_tau = card.get("tau_minutes", card.get("training", {}).get("tau_minutes"))
    if card_tau is None:
        pytest.skip("model card does not record tau")
    assert float(card_tau) == float(model["tau_minutes"]), (
        "The model card describes a different model than the one being served. "
        "Re-run scripts/05_train_production_model.py."
    )


def test_feature_columns_match_between_model_and_card():
    model = _real_model()
    card_path = MODELS / "MODEL_CARD.json"
    if not card_path.exists():
        pytest.skip("no model card")
    card = json.loads(card_path.read_text(encoding="utf-8"))
    n = card.get("n_features", card.get("training", {}).get("n_features"))
    if n is None:
        pytest.skip("model card does not record feature count")
    assert int(n) == len(model["feature_cols"])
