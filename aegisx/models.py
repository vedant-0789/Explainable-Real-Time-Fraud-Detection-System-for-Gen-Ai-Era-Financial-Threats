"""Baselines and fusion variants. One interface, so the comparison is fair.

Every model sees the SAME temporal split and the SAME feature frame; they differ
only in which columns they are allowed to use and in the learner. Reporting a
fusion gain against a weak payment-only baseline would be meaningless, so the
payment-only arm gets the same tuned gradient booster that the fusion arm does.

Fusion variants, all three reported:
  feature_fusion  one model over payment + conversation columns.
  late_fusion     payment model and conversation score calibrated separately,
                  combined by logistic regression. This is what a bank could
                  deploy without retraining its payment model -- the realistic
                  integration path, so it matters even if it scores lower.
  gated_fusion    learns how much to trust the conversation channel from how
                  recent and how confident it is.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
import pandas as pd

from aegisx.features import (
    CONVERSATION_FEATURES, PAYMENT_FEATURES, assert_no_leakage,
)

RANDOM_STATE = 0


# ---------------------------------------------------------------------------
# Baseline 0: hand-written rules (what a bank actually runs today)
# ---------------------------------------------------------------------------

class RuleBaseline:
    """A plausible hand-written rule set over pre-authorisation fields.

    Included because "we beat a rule engine" is the claim a bank cares about,
    and because a rule engine is a genuinely strong baseline at low FPR. The
    weights are hand-set, not fitted; that is the point of a rule engine.
    """
    name = "rules"
    uses = "payment"

    RULES: tuple[tuple[str, str, float, float], ...] = (
        # (feature, op, threshold, score contribution)
        ("payee_is_new", ">=", 1.0, 0.25),
        ("amount_z_vs_customer", ">=", 1.5, 0.25),
        ("amount_to_balance_ratio", ">=", 0.5, 0.15),
        ("screen_share_active", ">=", 1.0, 0.30),
        ("is_new_device", ">=", 1.0, 0.10),
        ("is_late_night", ">=", 1.0, 0.05),
        ("hour_dev_from_typical", ">=", 6.0, 0.05),
        ("amount_edit_count", ">=", 2.0, 0.10),
        ("log_session_seconds", ">=", 4.1, 0.10),   # ~60s on the confirm screen
        ("txn_count_1h", ">=", 3.0, 0.05),
    )

    def fit(self, X: pd.DataFrame, y) -> "RuleBaseline":
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        s = np.zeros(len(X))
        for feat, op, thr, w in self.RULES:
            if feat not in X.columns:
                continue
            v = X[feat].to_numpy(dtype=float)
            hit = v >= thr if op == ">=" else v <= thr
            s += np.where(hit, w, 0.0)
        p = np.clip(s / 1.4, 0.0, 0.999)
        return np.column_stack([1 - p, p])


class ScamRuleBaselineV0:
    """The v0 keyword scam detector, kept as a named baseline.

    It scores the CONVERSATION only, by keyword matching, exactly as
    legacy/backend_v0/scam_call_detector.py did. Its known failure -- scoring
    "never share your OTP" as HIGH risk -- is why it is a baseline and not the
    system. Operates on conv_score-free inputs: it needs the text, so it is
    evaluated separately in scripts/04_experiments.py.
    """
    name = "keyword_rules_v0"
    uses = "conversation_text"

    HIGH_RISK = {
        "otp_phishing": ["otp", "pin", "verification code", "cvv", "password",
                         "6-digit code", "one-time password"],
        "urgency_coercion": ["immediately", "urgent", "account blocked",
                             "within 10 minutes", "suspended", "legal action",
                             "warrant", "police"],
        "authority_impersonation": ["bank security", "fraud department",
                                    "cyber crime", "tax inspector", "rbi officer",
                                    "support manager", "fedex customs"],
        "remote_access": ["anydesk", "teamviewer", "quicksupport", "download app",
                          "screen share"],
        "financial_coercion": ["wire transfer", "transfer money to safe account",
                               "gift card", "bitcoin", "crypto", "refund fee"],
    }
    WEIGHTS = {"otp_phishing": 0.45, "urgency_coercion": 0.25,
               "authority_impersonation": 0.20, "remote_access": 0.35,
               "financial_coercion": 0.30}

    def score_text(self, text: str) -> float:
        low = (text or "").lower()
        s = 0.05
        for group, kws in self.HIGH_RISK.items():
            if any(k in low for k in kws):
                s += self.WEIGHTS[group]
        return float(min(0.99, max(0.01, s)))

    def predict_proba_text(self, texts: Sequence[str]) -> np.ndarray:
        p = np.array([self.score_text(t) for t in texts])
        return np.column_stack([1 - p, p])


# ---------------------------------------------------------------------------
# Learned models
# ---------------------------------------------------------------------------

def _xgb(seed: int = RANDOM_STATE, spw: float = 1.0):
    import xgboost as xgb
    return xgb.XGBClassifier(
        n_estimators=600, max_depth=5, learning_rate=0.04,
        subsample=0.9, colsample_bytree=0.8, min_child_weight=4,
        reg_lambda=3.0, gamma=0.3, eval_metric="aucpr",
        random_state=seed, n_jobs=4, scale_pos_weight=spw, tree_method="hist",
    )


def _lgbm(seed: int = RANDOM_STATE, spw: float = 1.0):
    import lightgbm as lgb
    return lgb.LGBMClassifier(
        n_estimators=600, num_leaves=31, learning_rate=0.04,
        subsample=0.9, subsample_freq=1, colsample_bytree=0.8,
        min_child_samples=30, reg_lambda=3.0, random_state=seed,
        n_jobs=4, verbose=-1, scale_pos_weight=spw,
    )


def _lr(seed: int = RANDOM_STATE):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    return Pipeline([
        ("imp", _Imputer()),
        ("sc", StandardScaler()),
        ("clf", LogisticRegression(max_iter=4000, class_weight="balanced",
                                   random_state=seed)),
    ])


def _rf(seed: int = RANDOM_STATE):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.pipeline import Pipeline
    return Pipeline([
        ("imp", _Imputer()),
        ("clf", RandomForestClassifier(
            n_estimators=400, min_samples_leaf=3, max_features="sqrt",
            class_weight="balanced_subsample", random_state=seed, n_jobs=4)),
    ])


class _Imputer:
    """Median impute, fitted on train only. Sklearn's SimpleImputer would do,
    but this keeps the fitted statistics inspectable for the model card."""
    def __init__(self):
        self.med_: np.ndarray | None = None

    def fit(self, X, y=None):
        self.med_ = np.nanmedian(np.asarray(X, dtype=float), axis=0)
        self.med_ = np.where(np.isnan(self.med_), 0.0, self.med_)
        return self

    def transform(self, X):
        A = np.asarray(X, dtype=float).copy()
        idx = np.where(np.isnan(A))
        if len(idx[0]):
            A[idx] = np.take(self.med_, idx[1])
        return A

    def fit_transform(self, X, y=None):
        return self.fit(X, y).transform(X)

    def get_params(self, deep=True):
        return {}

    def set_params(self, **kw):
        return self


@dataclass
class ModelSpec:
    name: str
    uses: str                  # "payment" | "conversation" | "both"
    builder: object
    features: tuple[str, ...] = ()


def spec_table(seed: int, spw: float) -> list[ModelSpec]:
    P, C = tuple(PAYMENT_FEATURES), tuple(CONVERSATION_FEATURES)
    return [
        ModelSpec("rules", "payment", lambda: RuleBaseline(), P),
        ModelSpec("logreg_payment", "payment", lambda: _lr(seed), P),
        ModelSpec("rf_payment", "payment", lambda: _rf(seed), P),
        ModelSpec("xgb_payment", "payment", lambda: _xgb(seed, spw), P),
        ModelSpec("lgbm_payment", "payment", lambda: _lgbm(seed, spw), P),
        ModelSpec("conv_score_only", "conversation", lambda: _ConvScoreOnly(), ("conv_score",)),
        ModelSpec("xgb_conv_only", "conversation", lambda: _xgb(seed, spw), C),
        ModelSpec("late_fusion", "both", lambda: LateFusion(seed, spw), P + C),
        ModelSpec("gated_fusion", "both", lambda: GatedFusion(seed, spw), P + C),
        ModelSpec("feature_fusion", "both", lambda: _xgb(seed, spw), P + C),
    ]


class _ConvScoreOnly:
    """The handset score, used directly as the payment risk. The cheapest
    possible 'fusion': forward the number and threshold it."""
    def fit(self, X, y): return self
    def predict_proba(self, X):
        p = np.clip(np.asarray(X).reshape(len(X), -1)[:, 0], 0, 1)
        return np.column_stack([1 - p, p])


class LateFusion:
    """Score each channel separately, then combine. No retraining of the
    payment model is required, which is why a bank would actually do this."""
    def __init__(self, seed=RANDOM_STATE, spw=1.0):
        self.seed, self.spw = seed, spw
        self.pay = _xgb(seed, spw)
        self.conv = _xgb(seed, spw)
        from sklearn.linear_model import LogisticRegression
        self.head = LogisticRegression(max_iter=2000, class_weight="balanced",
                                       random_state=seed)

    def fit(self, X: pd.DataFrame, y):
        P = [c for c in PAYMENT_FEATURES if c in X.columns]
        C = [c for c in CONVERSATION_FEATURES if c in X.columns]
        self.P, self.C = P, C
        # Out-of-fold base scores, so the head is not fitted on in-sample
        # predictions (which would make it over-trust the base models).
        from sklearn.model_selection import StratifiedKFold
        y = np.asarray(y)
        oof = np.zeros((len(X), 2))
        skf = StratifiedKFold(n_splits=4, shuffle=True, random_state=self.seed)
        for tr, va in skf.split(X, y):
            a = _xgb(self.seed, self.spw).fit(X.iloc[tr][P], y[tr])
            b = _xgb(self.seed, self.spw).fit(X.iloc[tr][C], y[tr])
            oof[va, 0] = a.predict_proba(X.iloc[va][P])[:, 1]
            oof[va, 1] = b.predict_proba(X.iloc[va][C])[:, 1]
        self.pay.fit(X[P], y)
        self.conv.fit(X[C], y)
        self.head.fit(_logit(oof), y)
        return self

    def predict_proba(self, X: pd.DataFrame):
        Z = np.column_stack([self.pay.predict_proba(X[self.P])[:, 1],
                             self.conv.predict_proba(X[self.C])[:, 1]])
        return self.head.predict_proba(_logit(Z))


class GatedFusion:
    """Payment score, adjusted by conversation evidence through a learned gate.

    p = sigma( f_pay(x) + g(evidence) * h(conv) )

    The gate g sees only how trustworthy the conversation evidence is -- how
    recent, how many contacts, whether it was observed at all -- so under heavy
    partial observability it can learn to discount the channel rather than
    treating a missing conversation as a safe one.
    """
    def __init__(self, seed=RANDOM_STATE, spw=1.0):
        self.seed, self.spw = seed, spw
        self.pay = _xgb(seed, spw)
        from sklearn.linear_model import LogisticRegression
        self.head = LogisticRegression(max_iter=3000, class_weight="balanced",
                                       random_state=seed)

    GATE = ("conv_present", "conv_count_72h", "log_conv_age_minutes")

    def fit(self, X: pd.DataFrame, y):
        P = [c for c in PAYMENT_FEATURES if c in X.columns]
        C = [c for c in CONVERSATION_FEATURES if c in X.columns]
        self.P, self.C = P, C
        y = np.asarray(y)
        from sklearn.model_selection import StratifiedKFold
        oof = np.zeros(len(X))
        skf = StratifiedKFold(n_splits=4, shuffle=True, random_state=self.seed)
        for tr, va in skf.split(X, y):
            a = _xgb(self.seed, self.spw).fit(X.iloc[tr][P], y[tr])
            oof[va] = a.predict_proba(X.iloc[va][P])[:, 1]
        self.pay.fit(X[P], y)
        self.head.fit(self._design(X, oof), y)
        return self

    def _design(self, X: pd.DataFrame, pay_p: np.ndarray) -> np.ndarray:
        lp = _logit(pay_p.reshape(-1, 1)).ravel()
        conv = X["conv_score_decayed"].to_numpy(dtype=float)
        gate = X[[c for c in self.GATE if c in X.columns]].to_numpy(dtype=float)
        inter = gate * conv.reshape(-1, 1)
        crit = X["conv_critical_tactic_count"].to_numpy(dtype=float).reshape(-1, 1)
        return np.column_stack([lp, conv, gate, inter, crit, conv * lp])

    def predict_proba(self, X: pd.DataFrame):
        p = self.pay.predict_proba(X[self.P])[:, 1]
        return self.head.predict_proba(self._design(X, p))


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_tau(train: pd.DataFrame, val: pd.DataFrame, conversations: pd.DataFrame,
            candidates=(15, 30, 60, 90, 150, 240, 480, 1440), seed=RANDOM_STATE) -> dict:
    """Choose the evidence half-life on VALIDATION, never by hand and never on test."""
    from sklearn.metrics import average_precision_score

    from aegisx.features import FusionConfig, build_conversation_features

    pos = max(1, int(train["is_scam"].sum()))
    spw = (len(train) - pos) / pos
    rows = []
    best = (None, -1.0)
    for tau in candidates:
        cfg = FusionConfig(tau_minutes=float(tau))
        tr = build_conversation_features(train, conversations, cfg)
        va = build_conversation_features(val, conversations, cfg)
        cols = list(PAYMENT_FEATURES) + list(CONVERSATION_FEATURES)
        assert_no_leakage(cols)
        m = _xgb(seed, spw).fit(tr[cols], tr["is_scam"])
        ap = float(average_precision_score(va["is_scam"], m.predict_proba(va[cols])[:, 1]))
        rows.append({"tau_minutes": tau, "val_pr_auc": round(ap, 5)})
        if ap > best[1]:
            best = (tau, ap)
    return {"chosen_tau_minutes": best[0], "val_pr_auc": round(best[1], 5), "sweep": rows}
