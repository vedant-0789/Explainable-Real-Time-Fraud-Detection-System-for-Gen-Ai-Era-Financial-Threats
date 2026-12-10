"""Shared test setup.

Two things matter here:

1. The repository root goes on sys.path, so `backend.app` and `aegisx` import
   the same way they do when the server runs.

2. The API tests get their OWN database. They create payments, escalate cases
   (which freezes accounts) and deliberately tamper with the audit log to prove
   the chain notices. Doing that to backend/aegisx.db would quietly corrupt the
   demo the project is graded on.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TEST_DB = Path(tempfile.gettempdir()) / "aegisx_test.db"
_TEST_DB.unlink(missing_ok=True)

os.environ["AEGISX_ENV"] = "development"
os.environ["AEGISX_DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ.setdefault("AEGISX_DEMO_PASSWORD", "test-password-not-a-secret")


def _build_stand_in_models(dest: Path) -> None:
    """Train a tiny fusion model so the API suite can run without artefacts.

    models/*.joblib is gitignored -- it is 20 MB of trained weights, and a
    repository is not an artefact store -- so a fresh clone and every CI run
    starts without them. Five API tests silently depended on a model being
    present from a previous local training run, which meant the contract
    tests did not actually run in CI.

    This is deliberately NOT the real model and must never be mistaken for
    it. It is fitted on a handful of synthetic rows purely so the endpoints
    have something that implements predict_proba with the right feature
    names. Nothing here measures accuracy, and no number from this model is
    reported anywhere. Tests that care about model QUALITY belong in
    scripts/, which run against the real artefacts.
    """
    import joblib
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import GradientBoostingClassifier

    from aegisx.features import ALL_FEATURES

    cols = list(ALL_FEATURES)
    rng = np.random.default_rng(0)
    n = 400
    X = rng.normal(size=(n, len(cols)))
    # Make the conversation column genuinely predictive, so a scored scam in a
    # test still comes out above a scored benign payment and the policy has
    # something to act on.
    conv = cols.index("conv_score_decayed") if "conv_score_decayed" in cols else 0
    X[:, conv] = np.abs(X[:, conv]) / 4.0
    y = (X[:, conv] > 0.25).astype(int)
    X[y == 1, conv] += 0.5

    # Fit on a DataFrame so the estimator carries feature names and scoring,
    # which passes a named frame, does not warn on every single call.
    Xdf = pd.DataFrame(X, columns=cols)
    model = GradientBoostingClassifier(n_estimators=12, max_depth=2, random_state=0)
    model.fit(Xdf, y)

    dest.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": model, "feature_cols": cols, "tau_minutes": 90.0,
         "background": Xdf.iloc[:50], "STAND_IN_FOR_TESTS_ONLY": True},
        dest / "fusion_model.joblib",
    )


_models = ROOT / "models"
if not (_models / "fusion_model.joblib").exists():
    _stand_in = Path(tempfile.gettempdir()) / "aegisx_test_models"
    _build_stand_in_models(_stand_in)
    os.environ["AEGISX_MODELS_DIR"] = str(_stand_in)
    # The text detector is optional at load time (load_text_detector returns
    # None when absent) and the API degrades to payment-only, which the
    # privacy tests already cover. Left absent on purpose.
