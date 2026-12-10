"""Serving path. Calls THE SAME feature pipeline that training calls.

The v0 prototype computed features one way in the trainer and another way in the
API, and the frontend then read fields the API never returned. Here the serving
path imports `aegisx.features` and builds a DataFrame in exactly the training
shape, so train/serve skew is a type error rather than a silent accuracy loss.
`tests/test_train_serve_skew.py` asserts the two agree to 1e-9.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from aegisx.explain import (
    ShapExplainer, counterfactual_without_conversation, customer_warning,
)
from aegisx.features import (
    CONVERSATION_FEATURES, FusionConfig, build_conversation_features,
    build_payment_features,
)
from aegisx.policy import ACTIONS, CostModel, decide
from aegisx.tactic_rules import tag_with_spans

from .config import settings
from .models import Conversation, Customer, Payment

BANDS = ((0.80, "critical"), (0.50, "high"), (0.20, "medium"), (0.0, "low"))


def band(p: float) -> str:
    for thr, name in BANDS:
        if p >= thr:
            return name
    return "low"


@dataclass
class Bundle:
    model: object
    feature_cols: list[str]
    tau_minutes: float
    explainer: ShapExplainer


@lru_cache(maxsize=1)
def load_bundle() -> Bundle:
    p = Path(settings().models_dir) / "fusion_model.joblib"
    if not p.exists():
        raise RuntimeError(
            f"{p} is missing. Run: python scripts/05_train_production_model.py")
    d = joblib.load(p)
    return Bundle(model=d["model"], feature_cols=list(d["feature_cols"]),
                  tau_minutes=float(d["tau_minutes"]),
                  explainer=ShapExplainer(d["model"], d["feature_cols"], d.get("background")))


@lru_cache(maxsize=1)
def load_text_detector():
    p = Path(settings().models_dir) / "text_coercion.joblib"
    return joblib.load(p) if p.exists() else None


def _epoch_hours(t: dt.datetime) -> float:
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.timestamp() / 3600.0


def _history_frame(db: Session, cust: Customer, new: dict) -> pd.DataFrame:
    """The customer's completed payment history plus the payment being judged.

    History is what gives velocity and payee familiarity their meaning, so a
    customer the bank has never seen gets conservative values rather than zeros
    that look like a clean record.
    """
    rows = []
    hist = db.scalars(
        select(Payment).where(Payment.customer_id == cust.id)
        .order_by(Payment.created_at.asc())
    ).all()
    for h in hist:
        rows.append({
            "customer_id": cust.id, "t_hours": _epoch_hours(h.created_at),
            "hour": h.created_at.hour, "amount": float(h.amount),
            "payee_id": h.payee_id, "balance_before": float(cust.balance),
            "account_age_days": int(cust.account_age_days), "kyc_tier": int(cust.kyc_tier),
            "customer_typical_hour": int(cust.typical_hour),
            "customer_log_amt_mu": float(cust.log_amt_mu),
            "customer_log_amt_sigma": float(cust.log_amt_sigma),
            "is_new_device": 0, "screen_share_active": 0,
            "session_seconds_on_confirm": 20.0, "amount_edit_count": 0,
            "is_scam": 0, "payment_id": h.id,
        })
    rows.append(new)
    return pd.DataFrame(rows)


def _conversation_frame(db: Session, cust: Customer, now: dt.datetime,
                        window_hours: float = 72.0) -> pd.DataFrame:
    since = now - dt.timedelta(hours=window_hours)
    convs = db.scalars(
        select(Conversation).where(Conversation.customer_id == cust.id,
                                   Conversation.ended_at >= since)
        .order_by(Conversation.ended_at.asc())
    ).all()
    if not convs:
        return pd.DataFrame(columns=["customer_id", "t_hours", "score",
                                     "text_ref", "observed", "channel"])
    return pd.DataFrame([{
        "customer_id": cust.id, "t_hours": _epoch_hours(c.ended_at),
        "score": float(c.score),
        # The bank stores no transcript. Tactics were computed on the device and
        # arrive as labels; we round-trip them through text_ref ONLY because the
        # shared feature builder expects to derive tactics from text. When the
        # excerpt is absent (the production path) we synthesise a token string
        # from the stored labels so no transcript is ever required.
        "text_ref": c.local_excerpt or _tactics_to_tokens(c.tactics_json or []),
        "observed": 1, "channel": c.channel,
    } for c in convs])


_TOKEN = {
    "authority_impersonation": "cyber crime police officer",
    "threat_of_penalty": "account will be blocked arrest",
    "urgency": "immediately within 10 minutes",
    "secrecy": "do not tell your family",
    "credential_request": "share your otp",
    "remote_access": "install anydesk screen share",
    "payment_redirect": "transfer to safe account",
    "reward_lure": "guaranteed return lottery prize",
}


def _tactics_to_tokens(tactics: list[str]) -> str:
    """Reconstruct a minimal token string from tactic LABELS.

    This exists so the serving path needs no transcript. It is lossy on purpose:
    the bank only ever had the labels, so the bank's features can only ever be
    as rich as the labels.
    """
    return " ".join(_TOKEN.get(t, t.replace("_", " ")) for t in tactics)


def score_payment(db: Session, cust: Customer, *, amount: float, payee_id: str,
                  now: dt.datetime | None = None, is_new_device: bool = False,
                  screen_share_active: bool = False,
                  session_seconds: float = 20.0, amount_edits: int = 0,
                  costs: CostModel | None = None) -> dict:
    b = load_bundle()
    costs = costs or CostModel()
    now = now or dt.datetime.now(dt.timezone.utc)

    new = {
        "customer_id": cust.id, "t_hours": _epoch_hours(now), "hour": now.hour,
        "amount": float(amount), "payee_id": payee_id,
        "balance_before": float(cust.balance),
        "account_age_days": int(cust.account_age_days), "kyc_tier": int(cust.kyc_tier),
        "customer_typical_hour": int(cust.typical_hour),
        "customer_log_amt_mu": float(cust.log_amt_mu),
        "customer_log_amt_sigma": float(cust.log_amt_sigma),
        "is_new_device": int(is_new_device),
        "screen_share_active": int(screen_share_active),
        "session_seconds_on_confirm": float(session_seconds),
        "amount_edit_count": int(amount_edits),
        "is_scam": 0, "payment_id": "__candidate__",
    }

    frame = _history_frame(db, cust, new)
    feat = build_payment_features(frame)
    convs = _conversation_frame(db, cust, now)
    feat = build_conversation_features(feat, convs,
                                       FusionConfig(tau_minutes=b.tau_minutes))
    row = feat[feat.payment_id == "__candidate__"]
    if row.empty:                        # should not happen; fail loudly
        raise RuntimeError("candidate payment vanished from the feature frame")

    p_raw = float(b.model.predict_proba(row[b.feature_cols])[0, 1])
    cf = counterfactual_without_conversation(b.model, row, amount, b.feature_cols, costs)

    # ONE-SIDED EVIDENCE GUARD
    # ------------------------
    # The conversation channel may RAISE risk. It may not lower it.
    #
    # The fitted model treats a low conversation score as exculpatory, and
    # inside the simulator that is correct: conversations there are scored by
    # the very same detector that generated them, so the detector is reliable
    # BY CONSTRUCTION and a low score really does mean "not coercive".
    #
    # Deployment is not like that, and we measured the difference. On authored
    # scam CALL turns the detector catches 4 of 20 at a 0.5 threshold, with
    # PR-AUC 0.65 against 0.97 on its own SMS test fold -- a transfer gap of
    # 0.33, because every public corpus we could licence is SMS and chat while
    # the headline scam is a phone call. See results/channel_transfer.json and
    # scripts/10_channel_transfer.py.
    #
    # So in the real world a low conversation score mostly means "our detector
    # did not recognise this", not "nothing coercive was said". Letting that
    # subtract risk hands an attacker a lever: hold a scam call the detector
    # cannot read, and the victim's payment ends up scored SAFER than if no
    # call had happened at all. In the demo that was not hypothetical -- a
    # fake-bank-officer payment went from 0.748 (block) to 0.040 (verify)
    # purely because a conversation was observed and scored low.
    #
    # Absence of detected coercion is not evidence of absence.
    #
    # The guard's direction of effect is provable rather than estimated: since
    # p >= p_without by construction, it can only move actions toward MORE
    # friction. It cannot reduce recall and it cannot lower a false-alarm rate.
    # Offline metrics in results/experiments.json are reported WITHOUT it, so
    # no published number is flattered by it.
    p = max(p_raw, cf.p_without)
    guard_applied = p > p_raw + 1e-12

    pol = decide(np.array([p]), np.array([amount]), costs)
    action = str(pol.actions[0])
    exp = b.explainer.explain_row(row)

    env = {
        "conv_present": bool(row["conv_present"].iloc[0]),
        "conv_score": float(row["conv_score"].iloc[0]),
        "conv_age_minutes": float(np.expm1(row["log_conv_age_minutes"].iloc[0])),
        "conv_count_72h": int(row["conv_count_72h"].iloc[0]),
        "tactics": [c.replace("tac_", "") for c in CONVERSATION_FEATURES
                    if c.startswith("tac_") and float(row[c].iloc[0]) > 0],
    }
    warn = None
    if action in ("hold", "block", "verify") and env["tactics"]:
        warn = customer_warning(env["tactics"], amount,
                                bool(row["payee_is_new"].iloc[0]),
                                lang=cust.preferred_lang)

    return {
        "risk_score": p, "risk_band": band(p), "action": action,
        "expected_costs": {a: float(pol.expected_costs[0, i]) for i, a in enumerate(ACTIONS)},
        "explanation": exp,
        "evidence_guard": {
            "applied": guard_applied,
            "model_score": p_raw,
            "score_used": p,
            "why": ("The conversation channel may raise risk but never lower it. "
                    "Our detector catches 4 of 20 scam call turns, so a low "
                    "conversation score usually means we did not recognise the "
                    "call, not that the call was harmless."),
        },
        "counterfactual": {
            "p_with_conversation": cf.p_with, "p_without_conversation": cf.p_without,
            "action_with": cf.action_with, "action_without": cf.action_without,
            "changed": cf.changed, "statement": cf.statement,
        },
        "conversation_envelope": env,
        "customer_warning": warn,
        "features": {c: float(row[c].iloc[0]) for c in b.feature_cols},
    }


def analyse_transcript_server_side(text: str) -> dict:
    """ONLY for the demo's typed-transcript mode and for parity testing.

    In the real design this never runs: the handset scores the text and sends
    the envelope. It exists so the demo works on a device without the WASM/JS
    detector loaded, and the UI labels it clearly when it is used.
    """
    det = load_text_detector()
    tactics, spans = tag_with_spans(text or "")
    score = float(det.predict_proba([text or ""])[0, 1]) if det is not None else 0.0
    return {"score": score, "tactics": tactics, "spans": spans,
            "computed": "server", "note": "In production this runs on the device."}
