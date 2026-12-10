"""The vectorised feature walk must equal a naive causal loop, exactly.

build_payment_features was rewritten from an O(n^2) loop to searchsorted/cumsum
for speed. Velocity features are where fraud pipelines silently leak the future,
so the fast version is checked against an obviously-correct slow one rather than
trusted.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aegisx.features import build_payment_features  # noqa: E402


def _frame(seed: int = 0, n_cust: int = 7, n_each: int = 40) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(n_cust):
        times = np.sort(rng.uniform(0, 24 * 40, n_each))
        payees = [f"P{rng.integers(0, 6)}" for _ in range(n_each)]
        for t, pe in zip(times, payees):
            rows.append({
                "customer_id": f"C{c}", "t_hours": float(t), "hour": int(t % 24),
                "amount": float(np.exp(rng.normal(7.5, 1.0))), "payee_id": pe,
                "balance_before": 90000.0, "account_age_days": 800,
                "kyc_tier": 2, "customer_typical_hour": 14,
                "customer_log_amt_mu": 7.5, "customer_log_amt_sigma": 1.0,
                "is_new_device": 0, "screen_share_active": 0,
                "session_seconds_on_confirm": 20.0, "amount_edit_count": 0,
                "is_scam": 0,
            })
    df = pd.DataFrame(rows).sort_values("t_hours").reset_index(drop=True)
    df["payment_id"] = [f"PAY{i:06d}" for i in range(len(df))]
    return df


def _naive(df: pd.DataFrame) -> pd.DataFrame:
    """Unmistakably causal: for each row, look only at that customer's strictly
    earlier rows."""
    recs = []
    for cid, g in df.groupby("customer_id"):
        g = g.sort_values("t_hours")
        t = g["t_hours"].to_numpy(); a = g["amount"].to_numpy()
        pes = g["payee_id"].to_numpy(); ids = g["payment_id"].to_numpy()
        for k in range(len(g)):
            pt, pa = t[:k], a[:k]
            prior_pe = pes[:k]
            same = prior_pe == pes[k]
            recs.append({
                "payment_id": ids[k],
                "txn_count_1h": float(np.sum(pt > t[k] - 1.0)),
                "txn_count_24h": float(np.sum(pt > t[k] - 24.0)),
                "txn_count_7d": float(np.sum(pt > t[k] - 168.0)),
                "sum_24h": float(pa[pt > t[k] - 24.0].sum()),
                "sum_7d": float(pa[pt > t[k] - 168.0].sum()),
                "hours_since_prev_txn": float(t[k] - pt[-1]) if k else np.nan,
                "payee_familiarity": float(same.sum()),
                "payee_is_new": 0.0 if same.any() else 1.0,
                "n_distinct_payees_so_far": float(len(set(prior_pe.tolist()))),
                "amount_pctile": float((pa < a[k]).mean()) if k else np.nan,
            })
    return pd.DataFrame(recs).set_index("payment_id")


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_vectorised_matches_naive(seed):
    df = _frame(seed)
    fast = build_payment_features(df).set_index("payment_id")
    slow = _naive(df)
    assert set(fast.index) == set(slow.index)
    slow = slow.loc[fast.index]

    np.testing.assert_allclose(fast["txn_count_1h"], slow["txn_count_1h"])
    np.testing.assert_allclose(fast["txn_count_24h"], slow["txn_count_24h"])
    np.testing.assert_allclose(fast["txn_count_7d"], slow["txn_count_7d"])
    np.testing.assert_allclose(fast["log_txn_sum_24h"], np.log1p(slow["sum_24h"]), rtol=1e-9)
    np.testing.assert_allclose(fast["log_txn_sum_7d"], np.log1p(slow["sum_7d"]), rtol=1e-9)
    np.testing.assert_allclose(fast["payee_is_new"], slow["payee_is_new"])
    np.testing.assert_allclose(fast["payee_familiarity"], slow["payee_familiarity"])
    np.testing.assert_allclose(fast["n_distinct_payees_so_far"], slow["n_distinct_payees_so_far"])
    np.testing.assert_allclose(fast["amount_pctile_vs_customer"],
                               slow["amount_pctile"].fillna(0.5), rtol=1e-9)
    exp_hs = slow["hours_since_prev_txn"].fillna(24 * 30).clip(0, 24 * 30)
    np.testing.assert_allclose(fast["hours_since_prev_txn"], exp_hs, rtol=1e-9)


def test_no_feature_uses_the_future():
    """Truncating the frame must not change the features of surviving rows.

    If any feature were computed over the whole timeline, chopping off the tail
    would move earlier rows. This is the real leakage test.
    """
    df = _frame(0)
    full = build_payment_features(df).set_index("payment_id")
    cut = df.sort_values("t_hours").iloc[: int(len(df) * 0.6)]
    part = build_payment_features(cut).set_index("payment_id")
    common = part.index
    num = [c for c in part.columns if part[c].dtype.kind in "fi"]
    pd.testing.assert_frame_equal(full.loc[common, num], part.loc[common, num],
                                  check_dtype=False, rtol=1e-9)
