"""THE shared feature pipeline. Training and serving both call this file.

Two rules govern everything here.

RULE 1 -- PRE-AUTHORISATION ONLY.
Every feature must be computable at the instant the customer taps Confirm,
from data the bank already holds. The v0 prototype failed this: it fed the model
`newbalanceOrig`, `newbalanceDest` and `is_balance_emptied`, which are
consequences of the payment. A model using them is reading the answer. The
forbidden-substring check in `assert_no_leakage` makes that failure loud.

RULE 2 -- CAUSAL VELOCITY.
Velocity and payee-history features are computed from a customer's STRICTLY
EARLIER payments. Computing them over the whole frame (a groupby mean, a rolling
window centred on the row) leaks the future into the past and is the most common
silent bug in fraud pipelines. `build_payment_features` walks each customer's
timeline forward, which is slower and correct.

The conversation block is deliberately thin: score, age, count, and tactic
one-hots. That thinness IS the privacy claim -- see `CONVERSATION_ENVELOPE`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from aegisx.tactics import TACTICS

# What the handset is permitted to send the bank. Nothing else crosses.
CONVERSATION_ENVELOPE = {
    "conv_score": "float in [0,1], the on-device detector's risk score",
    "conv_age_minutes": "minutes between the end of that contact and this payment",
    "conv_count_72h": "how many scored conversations in the last 72 hours",
    "conv_tactics": f"subset of {list(TACTICS)}, from the on-device rule layer",
}

PAYMENT_FEATURES: tuple[str, ...] = (
    # amount, in absolute and in customer-relative terms
    "log_amount", "amount_z_vs_customer", "amount_to_balance_ratio",
    "amount_pctile_vs_customer",
    # payee
    "payee_is_new", "payee_familiarity", "log_payee_last_paid_hours_ago",
    "n_distinct_payees_so_far",
    # velocity (causal)
    "txn_count_1h", "txn_count_24h", "txn_count_7d",
    "log_txn_sum_24h", "log_txn_sum_7d", "amount_vs_sum_24h",
    "hours_since_prev_txn",
    # timing
    "hour_sin", "hour_cos", "hour_dev_from_typical", "is_late_night",
    # account / device / session
    "log_account_age_days", "kyc_tier", "is_new_device", "screen_share_active",
    "log_session_seconds", "amount_edit_count",
    "log_balance_before",
)

CONVERSATION_FEATURES: tuple[str, ...] = (
    "conv_present", "conv_score", "conv_score_decayed",
    "log_conv_age_minutes", "conv_count_72h", "conv_critical_tactic_count",
) + tuple(f"tac_{t}" for t in TACTICS)

ALL_FEATURES: tuple[str, ...] = PAYMENT_FEATURES + CONVERSATION_FEATURES

# Any feature name containing one of these is rejected outright.
FORBIDDEN_SUBSTRINGS: tuple[str, ...] = (
    "newbalance", "new_balance", "balance_after", "postbalance", "post_balance",
    "is_balance_emptied", "error_balance", "isfraud", "is_fraud", "is_scam",
    "label", "target", "_family", "_tactics", "susceptib", "complies",
    "recovered", "outcome", "chargeback", "settled", "reported",
)

HUMAN_NAMES: dict[str, str] = {
    "log_amount": "Payment amount",
    "amount_z_vs_customer": "Amount vs this customer's normal",
    "amount_to_balance_ratio": "Share of available balance",
    "amount_pctile_vs_customer": "Amount percentile for this customer",
    "payee_is_new": "Payee never paid before",
    "payee_familiarity": "How often this payee has been paid",
    "log_payee_last_paid_hours_ago": "Time since this payee was last paid",
    "n_distinct_payees_so_far": "Number of payees known",
    "txn_count_1h": "Payments in the last hour",
    "txn_count_24h": "Payments in the last 24 hours",
    "txn_count_7d": "Payments in the last 7 days",
    "log_txn_sum_24h": "Total paid in the last 24 hours",
    "log_txn_sum_7d": "Total paid in the last 7 days",
    "amount_vs_sum_24h": "Amount vs last 24 hours of spend",
    "hours_since_prev_txn": "Time since previous payment",
    "hour_sin": "Time of day (cyclic)",
    "hour_cos": "Time of day (cyclic)",
    "hour_dev_from_typical": "Hours away from this customer's usual time",
    "is_late_night": "Late-night payment",
    "log_account_age_days": "Account age",
    "kyc_tier": "KYC tier",
    "is_new_device": "Payment from a new device",
    "screen_share_active": "Screen sharing active during payment",
    "log_session_seconds": "Time spent on the confirmation screen",
    "amount_edit_count": "Times the amount was edited",
    "log_balance_before": "Balance before the payment",
    "conv_present": "A scored conversation was seen",
    "conv_score": "On-device scam-conversation score",
    "conv_score_decayed": "Conversation score, decayed by how long ago it was",
    "log_conv_age_minutes": "Minutes since that conversation",
    "conv_count_72h": "Scored conversations in 72 hours",
    "conv_critical_tactic_count": "Number of high-severity tactics seen",
    **{f"tac_{t}": f"Tactic: {t.replace('_', ' ')}" for t in TACTICS},
}


def assert_no_leakage(feature_names) -> None:
    """Raise if any feature name looks like a post-event field or a label.

    A name check cannot prove a feature is causal, and it does not try to. It
    catches the specific, repeated mistake this project was built to avoid.
    Semantic checks live in tests/test_leakage.py, which also trains on shuffled
    labels and asserts the model collapses to chance.
    """
    bad = []
    for f in feature_names:
        low = str(f).lower()
        for s in FORBIDDEN_SUBSTRINGS:
            if s in low:
                bad.append((str(f), s))
    if bad:
        raise ValueError(
            "post-authorisation or label-derived features reached the model: "
            + "; ".join(f"{f!r} contains {s!r}" for f, s in bad)
        )


@dataclass(frozen=True)
class FusionConfig:
    """tau: the evidence half-life. Fitted on validation, never hand-picked."""
    tau_minutes: float = 90.0
    window_hours: float = 72.0


def _safe_log1p(x):
    return np.log1p(np.clip(np.asarray(x, dtype=float), 0, None))


def build_payment_features(payments: pd.DataFrame) -> pd.DataFrame:
    """Causal per-customer walk. payments must be sorted by t_hours ascending."""
    df = payments.sort_values(["customer_id", "t_hours"]).reset_index(drop=True)
    cols = ["txn_count_1h", "txn_count_24h", "txn_count_7d", "sum_24h", "sum_7d",
            "hours_since_prev_txn", "payee_familiarity", "payee_last_hrs",
            "n_payees", "amt_mean_hist", "amt_std_hist", "amt_pctile",
            "payee_is_new", "hist_n"]
    out = np.full((len(df), len(cols)), np.nan)

    t_all = df["t_hours"].to_numpy(dtype=float)
    a_all = df["amount"].to_numpy(dtype=float)
    payee_all = df["payee_id"].to_numpy()

    for _, idx in df.groupby("customer_id", sort=False).indices.items():
        idx = np.asarray(idx)
        t = t_all[idx]
        a = a_all[idx]
        k = len(idx)
        ar = np.arange(k, dtype=float)

        # Causal window counts/sums via searchsorted on the (sorted) timeline.
        # lo_x = index of the first prior payment inside the window; the count of
        # STRICTLY EARLIER payments in the window is then (i - lo_x).
        lo1 = np.searchsorted(t, t - 1.0, side="right")
        lo24 = np.searchsorted(t, t - 24.0, side="right")
        lo168 = np.searchsorted(t, t - 168.0, side="right")
        c1 = np.maximum(ar - lo1, 0.0)
        c24 = np.maximum(ar - lo24, 0.0)
        c7 = np.maximum(ar - lo168, 0.0)

        csum = np.concatenate(([0.0], np.cumsum(a)))
        s24 = csum[np.arange(k)] - csum[np.minimum(lo24, np.arange(k))]
        s7 = csum[np.arange(k)] - csum[np.minimum(lo168, np.arange(k))]

        hs = np.full(k, np.nan)
        hs[1:] = t[1:] - t[:-1]

        # expanding mean/std of PRIOR amounts
        m = np.full(k, np.nan); sd = np.full(k, np.nan)
        if k > 1:
            cs = csum[1:]
            cs2 = np.concatenate(([0.0], np.cumsum(a * a)))[1:]
            n_prior = ar.copy(); n_prior[0] = np.nan
            with np.errstate(invalid="ignore", divide="ignore"):
                m[1:] = cs[:-1] / ar[1:]
                var = cs2[:-1] / ar[1:] - m[1:] ** 2
                sd[1:] = np.sqrt(np.clip(var, 0, None))

        # percentile of this amount among prior amounts -- needs a sorted
        # insert, so this one stays a loop, but it is a cheap one.
        pct = np.full(k, np.nan)
        import bisect
        seen: list[float] = []
        for i in range(k):
            if i:
                pct[i] = bisect.bisect_left(seen, a[i]) / i
            bisect.insort(seen, a[i])

        # payee history
        fam = np.zeros(k); plast = np.full(k, np.nan)
        npay = np.zeros(k); isnew = np.ones(k)
        book: dict[object, tuple[int, float]] = {}
        for i in range(k):
            pk = payee_all[idx[i]]
            prev = book.get(pk)
            npay[i] = len(book)
            if prev is not None:
                fam[i] = prev[0]
                plast[i] = t[i] - prev[1]
                isnew[i] = 0.0
                book[pk] = (prev[0] + 1, t[i])
            else:
                book[pk] = (1, t[i])

        block = np.column_stack([c1, c24, c7, s24, s7, hs, fam, plast,
                                 npay, m, sd, pct, isnew, ar])
        out[idx] = block

    h = pd.DataFrame(out, columns=cols, index=df.index)

    f = pd.DataFrame(index=df.index)
    f["log_amount"] = _safe_log1p(df["amount"])
    mu = df["customer_log_amt_mu"].to_numpy()
    sg = np.clip(df["customer_log_amt_sigma"].to_numpy(), 1e-3, None)
    f["amount_z_vs_customer"] = (np.log(np.clip(df["amount"], 1, None)) - mu) / sg
    f["amount_to_balance_ratio"] = (df["amount"] / np.clip(df["balance_before"], 1, None)).clip(0, 5)
    f["amount_pctile_vs_customer"] = h["amt_pctile"].fillna(0.5)

    f["payee_is_new"] = h["payee_is_new"]
    f["payee_familiarity"] = h["payee_familiarity"]
    f["log_payee_last_paid_hours_ago"] = _safe_log1p(h["payee_last_hrs"].fillna(24 * 365))
    f["n_distinct_payees_so_far"] = h["n_payees"]

    f["txn_count_1h"] = h["txn_count_1h"]
    f["txn_count_24h"] = h["txn_count_24h"]
    f["txn_count_7d"] = h["txn_count_7d"]
    f["log_txn_sum_24h"] = _safe_log1p(h["sum_24h"])
    f["log_txn_sum_7d"] = _safe_log1p(h["sum_7d"])
    f["amount_vs_sum_24h"] = (df["amount"].to_numpy() / np.clip(h["sum_24h"].to_numpy(), 1, None)).clip(0, 50)
    f["hours_since_prev_txn"] = h["hours_since_prev_txn"].fillna(24 * 30).clip(0, 24 * 30)

    hour = df["hour"].to_numpy()
    f["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    f["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    dev = np.abs(hour - df["customer_typical_hour"].to_numpy())
    f["hour_dev_from_typical"] = np.minimum(dev, 24 - dev)
    f["is_late_night"] = ((hour >= 0) & (hour <= 5)).astype(int)

    f["log_account_age_days"] = _safe_log1p(df["account_age_days"])
    f["kyc_tier"] = df["kyc_tier"].astype(float)
    f["is_new_device"] = df["is_new_device"].astype(float)
    f["screen_share_active"] = df["screen_share_active"].astype(float)
    f["log_session_seconds"] = _safe_log1p(df["session_seconds_on_confirm"])
    f["amount_edit_count"] = df["amount_edit_count"].astype(float)
    f["log_balance_before"] = _safe_log1p(df["balance_before"])

    f = f[list(PAYMENT_FEATURES)]
    meta = df[["payment_id", "customer_id", "t_hours", "amount", "payee_id", "is_scam"]].copy()
    return pd.concat([meta.reset_index(drop=True), f.reset_index(drop=True)], axis=1)


def build_conversation_features(
    feat: pd.DataFrame,
    conversations: pd.DataFrame,
    cfg: FusionConfig = FusionConfig(),
    observed_only: bool = True,
    observability: float | None = None,
    rng: np.random.Generator | None = None,
    share_score_only: bool = True,
) -> pd.DataFrame:
    """Attach the conversation envelope to each payment.

    observability: if given, independently thin the OBSERVED conversations to
        this rate. This is the partial-observability sweep (RQ-b); it models the
        bank seeing only some of what the handsets detect.
    share_score_only: if False, the bank is given the raw tactic set AND the
        matched phrase count, i.e. more than the envelope allows. Used only to
        measure what the privacy restriction costs (RQ-c).
    """
    from aegisx.tactics import CRITICAL_TACTICS
    from aegisx.tactic_rules import tag

    conv = conversations
    if observed_only and "observed" in conv.columns:
        conv = conv[conv["observed"] == 1]
    if observability is not None:
        rng = rng or np.random.default_rng(0)
        keep = rng.random(len(conv)) < observability
        conv = conv[keep]
    conv = conv.sort_values("t_hours")

    # Tactics come from the RULE LAYER applied to the transcript on device --
    # never from the simulator's scenario id, which would be leakage (C6).
    tac_cache: dict[str, list[str]] = {}
    def tactics_of(text: str) -> list[str]:
        if text not in tac_cache:
            tac_cache[text] = tag(text)
        return tac_cache[text]

    by_cust: dict[str, tuple[np.ndarray, np.ndarray, list[str]]] = {}
    for cid, g in conv.groupby("customer_id", sort=False):
        by_cust[cid] = (g["t_hours"].to_numpy(), g["score"].to_numpy(),
                        g["text_ref"].astype(str).tolist())

    n = len(feat)
    cf = {c: np.zeros(n, dtype=float) for c in CONVERSATION_FEATURES}
    cf["log_conv_age_minutes"] = np.full(n, np.log1p(cfg.window_hours * 60))

    cust = feat["customer_id"].to_numpy()
    tpay = feat["t_hours"].to_numpy()

    for i in range(n):
        rec = by_cust.get(cust[i])
        if rec is None:
            continue
        ts, sc, tx = rec
        lo = tpay[i] - cfg.window_hours
        m = (ts < tpay[i]) & (ts >= lo)
        if not m.any():
            continue
        ts_m, sc_m = ts[m], sc[m]
        idx_m = np.flatnonzero(m)
        age_min = (tpay[i] - ts_m) * 60.0
        decayed = sc_m * np.exp(-age_min / max(cfg.tau_minutes, 1e-6))
        j = int(np.argmax(decayed))

        cf["conv_present"][i] = 1.0
        cf["conv_score"][i] = float(sc_m.max())
        cf["conv_score_decayed"][i] = float(decayed[j])
        cf["log_conv_age_minutes"][i] = float(np.log1p(age_min[j]))
        cf["conv_count_72h"][i] = float(m.sum())

        tacs = tactics_of(tx[idx_m[j]])
        if not share_score_only:
            # RQ-c upper bound: union over the whole window, not just the
            # strongest contact. More disclosure than the envelope permits.
            tacs = sorted({t for k in idx_m for t in tactics_of(tx[k])})
        for t in tacs:
            cf[f"tac_{t}"][i] = 1.0
        cf["conv_critical_tactic_count"][i] = float(len(set(tacs) & CRITICAL_TACTICS))

    out = feat.copy()
    for c in CONVERSATION_FEATURES:
        out[c] = cf[c]
    return out


def temporal_split(feat: pd.DataFrame, train_frac=0.6, val_frac=0.2):
    """Split by TIME, never at random. Fraud is non-stationary; a random split
    lets the model see the future and overstates every metric."""
    f = feat.sort_values("t_hours").reset_index(drop=True)
    n = len(f)
    i1, i2 = int(n * train_frac), int(n * (train_frac + val_frac))
    return f.iloc[:i1].copy(), f.iloc[i1:i2].copy(), f.iloc[i2:].copy()
